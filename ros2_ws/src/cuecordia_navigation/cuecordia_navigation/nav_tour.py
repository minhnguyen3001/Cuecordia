"""Send Nav2 to a sequence of semantic destinations and record measured metrics.

  ros2 run cuecordia_navigation nav_tour --goals kitchen meeting_room home --out /cuecordia/experiments/results/navigation/tour.json
Default tour: every destination in locations.yaml, then home.
"""
import argparse
import json
import math
import os
import subprocess

import rclpy
import yaml
from ament_index_python.packages import get_package_share_directory
from geometry_msgs.msg import PoseStamped, PoseWithCovarianceStamped
from nav2_simple_commander.robot_navigator import BasicNavigator, TaskResult
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import LaserScan

from cuecordia_navigation.metrics import min_valid_range, path_length, summarize, world_to_start_frame


def load_locations() -> dict:
    path = os.path.join(get_package_share_directory('cuecordia_simulation'), 'config', 'locations.yaml')
    with open(path) as f:
        return yaml.safe_load(f)


def make_pose(nav: BasicNavigator, x: float, y: float, yaw: float) -> PoseStamped:
    p = PoseStamped()
    p.header.frame_id = 'map'
    p.header.stamp = nav.get_clock().now().to_msg()
    p.pose.position.x, p.pose.position.y = float(x), float(y)
    p.pose.orientation.z, p.pose.orientation.w = math.sin(yaw / 2), math.cos(yaw / 2)
    return p


class Recorder:
    """Ground-truth trail (Gazebo pose, world == map frame), AMCL estimate and LiDAR clearance.

    Subscriptions live on the navigator node, which Nav2's helper spins while waiting.
    """

    def __init__(self, nav: BasicNavigator) -> None:
        self.trail, self.clearance, self.estimate = [], math.inf, None
        nav.create_subscription(PoseStamped, '/cuecordia/ground_truth_pose', self._truth, 20)
        nav.create_subscription(PoseWithCovarianceStamped, '/amcl_pose', self._amcl, 10)
        nav.create_subscription(LaserScan, '/scan', self._scan, qos_profile_sensor_data)

    def reset(self) -> None:
        self.trail, self.clearance = self.trail[-1:], math.inf

    def _truth(self, m: PoseStamped) -> None:
        self.trail.append((m.pose.position.x, m.pose.position.y))

    def _amcl(self, m: PoseWithCovarianceStamped) -> None:
        self.estimate = (m.pose.pose.position.x, m.pose.pose.position.y)

    def _scan(self, m: LaserScan) -> None:
        self.clearance = min(self.clearance, min_valid_range(m.ranges, m.range_min, m.range_max))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--goals', nargs='*', help='location names (default: all, then home)')
    ap.add_argument('--timeout', type=float, default=120.0, help='seconds (sim time) per goal')
    ap.add_argument('--out', help='write per-goal records + summary JSON here')
    ap.add_argument('--slam', action='store_true', help='running SLAM Toolbox instead of AMCL')
    ap.add_argument('--save-map', metavar='PATH', help='after the tour, save /map to PATH.{yaml,pgm}')
    args = ap.parse_args(rclpy.utilities.remove_ros_args()[1:])

    cfg = load_locations()
    locs, spawn = cfg['locations'], cfg['spawn']
    goals = args.goals or [n for n in locs if n != 'home'] + ['home']
    unknown = [g for g in goals if g not in locs]
    if unknown:
        raise SystemExit(f'unknown locations: {unknown}; known: {sorted(locs)}')

    rclpy.init()
    nav = BasicNavigator()
    nav.set_parameters([rclpy.parameter.Parameter('use_sim_time', value=True)])
    rec = Recorder(nav)
    if not args.slam:  # AMCL starts at the known spawn pose (the helper would otherwise publish the origin)
        nav.setInitialPose(make_pose(nav, spawn['x'], spawn['y'], spawn['yaw']))
    # 'robot_localization' tells the helper to skip waiting for AMCL (SLAM Toolbox provides map->odom).
    nav.waitUntilNav2Active(localizer='robot_localization' if args.slam else 'amcl')

    trials = []
    for name in goals:
        x, y, yaw = locs[name]['pose']
        rclpy.spin_once(nav, timeout_sec=0.2)
        start = rec.trail[-1] if rec.trail else (math.nan, math.nan)
        rec.reset()
        t0 = nav.get_clock().now()
        # SLAM Toolbox's map frame starts at the spawn pose; AMCL's map frame is the world frame.
        gx, gy, gyaw = (world_to_start_frame(x, y, yaw, (spawn['x'], spawn['y'], spawn['yaw']))
                        if args.slam else (x, y, yaw))
        nav.goToPose(make_pose(nav, gx, gy, gyaw))
        recoveries = 0
        while not nav.isTaskComplete():
            fb = nav.getFeedback()
            if fb:
                recoveries = max(recoveries, fb.number_of_recoveries)
            if (nav.get_clock().now() - t0).nanoseconds > args.timeout * 1e9:
                nav.cancelTask()
        result = nav.getResult()
        end = rec.trail[-1] if rec.trail else (math.nan, math.nan)
        trial = {
            'goal': name,
            'success': result == TaskResult.SUCCEEDED,
            'result': str(result),
            'time_s': (nav.get_clock().now() - t0).nanoseconds * 1e-9,
            'path_m': path_length(rec.trail),
            'straight_m': math.dist(start, (x, y)),
            'final_error_m': math.dist(end, (x, y)),  # ground truth
            'localization_error_m': math.dist(end, rec.estimate) if rec.estimate else None,
            'recoveries': recoveries,
            'min_clearance': rec.clearance,
        }
        trials.append(trial)
        nav.get_logger().info(json.dumps(trial))

    report = {'trials': trials, 'summary': summarize(trials)}
    print(json.dumps(report['summary'], indent=2))
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, 'w') as f:
            json.dump(report, f, indent=2)
    if args.save_map:
        # The default 2 s wait is sim time and too short under software rendering.
        subprocess.run(['ros2', 'run', 'nav2_map_server', 'map_saver_cli', '-f', args.save_map, '--ros-args',
                        '-p', 'use_sim_time:=true', '-p', 'save_map_timeout:=15.0'], check=True)
    nav.destroy_node()
    rclpy.shutdown()
