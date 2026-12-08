"""Act on intent estimates: drive with Nav2, ask when unsure, read the answer.

  EXECUTE  send a navigate_to_pose goal ("stop" cancels it)
  CLARIFY  stop driving, say the question on /cuecordia/robot_say, wait for /cuecordia/answer
  REJECT   say why; a drive in progress continues (stray noise must not stop the robot)
An answer is republished as an ordinary observation, so it passes through intent_fusion like any command.
/cuecordia/cancel (std_srvs/Trigger) stops everything. So does a spoken or gestured stop on /cuecordia/speech or
/cuecordia/gesture, read here directly so that it needs neither the robot's pose nor the other sensors' messages.
An instruction stamped before the last stop is ignored. Progress is on /cuecordia/task_status.
"""
import math

import rclpy
from rclpy.action import ActionClient
from rclpy.node import Node
from rclpy.time import Time
from tf2_ros import Buffer, TransformException, TransformListener

from action_msgs.msg import GoalStatus
from cuecordia_ai.dialogue import resolve_answer
from cuecordia_ai.types import GestureObservation, HeadPoseObservation
from cuecordia_ai.world import load_config, load_locations
from cuecordia_interfaces import msg as interfaces
from cuecordia_perception.conversions import gesture_msg, head_msg, speech_msg
from geometry_msgs.msg import PoseStamped
from nav2_msgs.action import NavigateToPose
from std_msgs.msg import Header, String
from std_srvs.srv import Trigger


class TaskManager(Node):
    def __init__(self, **node_kwargs):
        super().__init__('task_manager', **node_kwargs)
        self.timeout = self.declare_parameter('question_timeout_s', 30.0).value
        self.locs, self.cfg = load_locations(), load_config()
        self.human = None
        self.question = None          # (IntentEstimate that asked, when)
        self.goal_key = None          # what is being driven to, to ignore repeats
        self.goal_handle = None            # accepted Nav2 goal
        self.generation = 0           # bumped by every new goal and cancel, so late replies are recognised
        self.last_reject = ''
        self.last_stop = 0            # ns on this node's clock of the last user stop
        self.stop_min = self.cfg['decision']['stop_min_confidence']
        self.tf = Buffer()
        self.listener = TransformListener(self.tf, self)
        self.nav = ActionClient(self, NavigateToPose, 'navigate_to_pose')
        self.say_pub = self.create_publisher(String, '/cuecordia/robot_say', 10)
        self.status_pub = self.create_publisher(String, '/cuecordia/task_status', 10)
        self.speech_pub = self.create_publisher(interfaces.SpeechObservation, '/cuecordia/speech', 10)
        self.gesture_pub = self.create_publisher(interfaces.GestureObservation, '/cuecordia/gesture', 10)
        self.head_pub = self.create_publisher(interfaces.HeadPoseObservation, '/cuecordia/head_pose', 10)
        self.human_pub = self.create_publisher(PoseStamped, '/cuecordia/human_pose', 10)
        self.create_subscription(interfaces.IntentEstimate, '/cuecordia/intent', self.on_intent, 10)
        self.create_subscription(String, '/cuecordia/answer', self.on_answer, 10)
        self.create_subscription(interfaces.SpeechObservation, '/cuecordia/speech',
                                 lambda m: self.on_sensed_stop(m.action, m.confidence), 10)
        self.create_subscription(interfaces.GestureObservation, '/cuecordia/gesture',
                                 lambda m: self.on_sensed_stop(m.gesture, m.confidence), 10)
        self.create_subscription(PoseStamped, '/cuecordia/human_pose', lambda m: setattr(self, 'human', m), 10)
        self.create_service(Trigger, '/cuecordia/cancel', self.on_cancel)

    # ---------------------------------------------------------------- talking
    def say(self, text: str):
        self.get_logger().info(f'says: {text}')
        self.say_pub.publish(String(data=text))

    def status(self, text: str):
        self.status_pub.publish(String(data=text))

    # ---------------------------------------------------------------- intents and answers
    def on_sensed_stop(self, what: str, confidence: float):
        if what == 'stop' and round(confidence, 4) >= self.stop_min:
            self.halt('Stopping.')

    def on_intent(self, est):
        stamp = est.header.stamp.sec * 10 ** 9 + est.header.stamp.nanosec
        if est.decision == 'EXECUTE' and 0 < stamp < self.last_stop:
            if est.action == 'stop':
                self.stop()           # usually the stop already obeyed from the sensor topic: no second announcement
            return                    # anything else given before the last stop is void
        if est.decision == 'EXECUTE':
            self.question, self.last_reject = None, ''
            if est.action == 'stop':
                self.halt('Stopping.')
            elif not est.has_goal:
                self.say("I don't know where that is.")
            else:
                self.drive(est)
        elif est.decision == 'CLARIFY':
            self.stop()
            repeat = self.question is not None and self.question[0].question == est.question
            self.question = (est, self.get_clock().now())
            if not repeat:
                self.status('asking')
                self.say(est.question)
        else:
            text = f'{est.explanation} {est.question}'.strip()
            if text != self.last_reject:
                self.last_reject = text
                self.say(text)

    def on_answer(self, msg: String):
        self.last_reject = ''         # whatever stops this answer is worth saying again
        asked = self.question
        heard = resolve_answer(msg.data, asked[0] if asked else interfaces.IntentEstimate(), self.locs, self.cfg)
        if heard is not None and heard.action == 'stop':
            self.halt('Stopping.')
        elif asked is None:
            self.say("I haven't asked anything. Give me an instruction.")
        elif (self.get_clock().now() - asked[1]).nanoseconds > self.timeout * 1e9:
            self.question = None
            self.status('idle')
            self.say('That question has expired. Please tell me again.')
        elif heard is None:
            self.question = None
            self.status('idle')
            self.say("Okay, I'll stay here.")
        elif heard.action == 'unknown':
            self.say(f'Sorry, I did not get that. {asked[0].question}')
        elif self.human is None:
            self.say("I don't know where you are, so I can't act on that.")
        else:
            self.question = None
            self.publish_command(heard)

    def publish_command(self, speech):
        header = Header(stamp=self.get_clock().now().to_msg(), frame_id='map')
        self.speech_pub.publish(speech_msg(speech, header))
        self.gesture_pub.publish(gesture_msg(GestureObservation(), header))
        self.head_pub.publish(head_msg(HeadPoseObservation(), header))
        self.human_pub.publish(PoseStamped(header=header, pose=self.human.pose))

    def on_cancel(self, _request, response):
        self.halt('Cancelled.')
        response.success, response.message = True, 'stopped'
        return response

    # ---------------------------------------------------------------- driving
    def goal_yaw(self, est) -> float:
        """The place's approach heading; facing the person when called; otherwise keep the current heading."""
        if est.action in ('go_to', 'come_back') and est.target in self.locs:
            return self.locs[est.target].pose[2]
        if est.action == 'come_here' and self.human is not None:
            p = self.human.pose.position
            return math.atan2(p.y - est.goal.y, p.x - est.goal.x)
        try:
            q = self.tf.lookup_transform('map', 'base_footprint', Time()).transform.rotation
            return 2 * math.atan2(q.z, q.w)
        except TransformException:
            return 0.0

    def drive(self, est):
        key = (est.action, est.target, round(est.goal.x, 1), round(est.goal.y, 1))
        if key == self.goal_key:
            return
        if not self.nav.server_is_ready():
            self.say('Navigation is not ready yet.')
            return
        self.stop()
        self.goal_key, generation = key, self.generation
        yaw = self.goal_yaw(est)
        goal = NavigateToPose.Goal()
        goal.pose.header.frame_id = 'map'
        goal.pose.header.stamp = self.get_clock().now().to_msg()
        goal.pose.pose.position.x, goal.pose.pose.position.y = est.goal.x, est.goal.y
        goal.pose.pose.orientation.z, goal.pose.pose.orientation.w = math.sin(yaw / 2), math.cos(yaw / 2)
        name = f'the {self.locs[est.target].label}' if est.target in self.locs else est.action.replace('_', ' ')
        self.status(f'navigating: {name}')
        self.nav.send_goal_async(goal).add_done_callback(lambda f: self.on_goal_response(f, generation))

    def on_goal_response(self, future, generation):
        handle = future.result() if future.exception() is None else None
        if generation != self.generation:          # stopped or replaced while Nav2 was still deciding
            if handle is not None and handle.accepted:
                handle.cancel_goal_async()
            return
        if handle is None or not handle.accepted:
            self.goal_key = None
            self.status('failed')
            self.say('I cannot drive there.')
            return
        self.goal_handle = handle
        handle.get_result_async().add_done_callback(lambda f: self.on_result(f.result().status, generation))

    def on_result(self, status, generation):
        if generation != self.generation:
            return
        self.goal_key = self.goal_handle = None
        if status == GoalStatus.STATUS_SUCCEEDED:
            self.status('arrived')
            self.say("I'm there.")
        else:
            self.status('failed')
            self.say("I couldn't get there.")

    def halt(self, announce: str):
        """A stop from the user: also drops the question and anything instructed before it."""
        self.last_stop = self.get_clock().now().nanoseconds
        self.question = None
        self.stop(announce)

    def stop(self, announce: str = ''):
        self.generation += 1
        if self.goal_handle is not None:
            self.goal_handle.cancel_goal_async()
        self.goal_key = self.goal_handle = None
        if announce:
            self.status('stopped')
            self.say(announce)


def main():
    rclpy.init()
    node = TaskManager()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
