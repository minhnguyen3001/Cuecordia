"""Confidence-aware rule-based fusion of speech, gesture and head pose (Approach 1).

Each modality that carries information about WHERE to go gives a likelihood over the destinations.
They are combined log-linearly, each weighted by its configured weight times its own confidence:

    log P(d) = sum_m  w_m * c_m * log L_m(d)   (normalised)

so a missing or unsure modality simply contributes less. Then the decision rule:
  * stop (spoken or gestured) is always obeyed, at a low confidence bar;
  * speech and gesture that point to disjoint sets of places is a CONFLICT -> ask;
  * EXECUTE only if the best destination has P >= execute_min_posterior and leads the runner-up
    by execute_min_margin; otherwise ask which of the plausible places was meant;
  * a target from pointing alone is always confirmed before moving;
  * nothing usable -> REJECT with a hint.
Head pose is weak evidence: it shifts probabilities but its disagreements never block a decision.
"""
import math
from typing import Dict, List, Optional, Tuple

import numpy as np

from cuecordia_ai.types import (CLARIFY, EXECUTE, REJECT, GestureObservation, HeadPoseObservation, IntentEstimate,
                            Pose2D, SpeechObservation)
from cuecordia_ai.world import Location, relative_bearing, wrap

MOVE_ACTIONS = ('come_here', 'come_back', 'move_forward', 'move_backward')
GESTURE_ACTIONS = {'come_here': 'come_here', 'move_forward': 'move_forward', 'move_backward': 'move_backward'}
OPPOSITE = {'come_here': {'move_backward'}, 'come_back': {'move_backward'},
            'move_forward': {'move_backward'}, 'move_backward': {'move_forward', 'come_here'}}
ACTION_TEXT = {'come_here': 'come to you', 'come_back': 'go back home', 'move_forward': 'move forward',
               'move_backward': 'move backward', 'stop': 'stop'}


def _norm(v: np.ndarray) -> np.ndarray:
    return v / v.sum()


def speech_likelihood(sp: SpeechObservation, locs: Dict[str, Location], human: Pose2D, cfg: dict) -> Optional[np.ndarray]:
    """None when the utterance says nothing about which place (missing, other action, "go there")."""
    if not sp.available or sp.action != 'go_to' or not sp.target:
        return None
    lc = cfg['likelihood']
    keys = list(locs)
    floor = lc['floor']
    if sp.target in locs:
        return _norm(np.array([lc['named_target'] if k == sp.target else floor for k in keys]))
    category, _, room = sp.target.partition('@')         # "table@living_room": a table in that room
    members = [k for k in keys if locs[k].category == category and room in ('', locs[k].room)]
    if not members:
        return None
    if sp.qualifier == 'nearest':
        d = {k: math.dist((human.x, human.y), locs[k].point) for k in members}
        w = {k: math.exp(-(d[k] - min(d.values())) / lc['nearest_temperature_m']) for k in members}
        return _norm(np.array([floor + (1 - floor) * w[k] if k in members else floor for k in keys]))
    if sp.qualifier in ('left', 'right'):
        def side(k: str) -> float:
            left = relative_bearing(human, locs[k].point) > 0
            return lc['side_match'] if left == (sp.qualifier == 'left') else 1 - lc['side_match']
        return _norm(np.array([side(k) if k in members else floor for k in keys]))
    return _norm(np.array([1.0 if k in members else floor for k in keys]))


def direction_likelihood(angle: float, sigma_deg: float, locs: Dict[str, Location], human: Pose2D, cfg: dict) -> np.ndarray:
    """Gaussian in the angle between a human-relative direction and each place, plus a floor."""
    sigma = math.radians(sigma_deg)
    err = np.array([wrap(relative_bearing(human, loc.point) - angle) for loc in locs.values()])
    return _norm(cfg['likelihood']['floor'] + np.exp(-0.5 * (err / sigma) ** 2))


def _usable_speech(sp: SpeechObservation, cfg: dict) -> bool:
    return sp.available and sp.action != 'unknown' and sp.confidence >= cfg['speech']['min_confidence']


def _plausible(lik: np.ndarray, ratio: float) -> set:
    return set(np.flatnonzero(lik >= ratio * lik.max()))


def _label(locs: Dict[str, Location], key: str) -> str:
    return f'the {locs[key].label}'


def _join_or(items: List[str]) -> str:
    return items[0] if len(items) == 1 else ', '.join(items[:-1]) + ' or ' + items[-1]


def modality_likelihoods(speech: SpeechObservation, gesture: GestureObservation, head: HeadPoseObservation,
                         locs: Dict[str, Location], human: Pose2D, cfg: dict
                         ) -> Tuple[Dict[str, Tuple[np.ndarray, float]], List[str]]:
    """{modality: (likelihood over destinations, confidence)} for the modalities that say where, plus notes."""
    liks: Dict[str, Tuple[np.ndarray, float]] = {}
    notes: List[str] = []
    if _usable_speech(speech, cfg):
        sl = speech_likelihood(speech, locs, human, cfg)
        if sl is not None:
            liks['speech'] = (sl, speech.confidence)
    if gesture.available and gesture.gesture in ('point_left', 'point_right') and not math.isnan(gesture.pointing_angle):
        liks['gesture'] = (direction_likelihood(gesture.pointing_angle, cfg['likelihood']['gesture_sigma_deg'],
                                                locs, human, cfg), gesture.confidence)
    if head.available and head.confidence > 0:
        if abs(math.degrees(head.yaw)) < cfg['head']['looking_at_robot_deg']:
            notes.append('Gaze is on the robot, so it says nothing about the destination.')
        else:
            liks['head'] = (direction_likelihood(head.yaw, cfg['likelihood']['head_sigma_deg'], locs, human, cfg),
                            head.confidence)
    return liks, notes


def posterior(liks: Dict[str, Tuple[np.ndarray, float]], weights: dict) -> np.ndarray:
    """Log-linear combination: log P(d) = sum_m w_m * c_m * log L_m(d), normalised. Needs at least one modality."""
    logp = sum(weights[m] * c * np.log(lik) for m, (lik, c) in liks.items())
    return _norm(np.exp(logp - logp.max()))


def fuse(speech: SpeechObservation, gesture: GestureObservation, head: HeadPoseObservation,
         locs: Dict[str, Location], human: Pose2D, robot: Pose2D, cfg: dict) -> IntentEstimate:
    est = _decide(speech, gesture, head, locs, human, robot, cfg)
    # "we ate in the kitchen yesterday" names a place without asking to go there: confirm before driving
    if speech.mention and est.decision == EXECUTE and est.action in ('go_to', 'come_back'):
        place = ACTION_TEXT['come_back'] if est.action == 'come_back' else locs[est.target].label
        est.decision = CLARIFY
        est.question = f'Do you want me to {place}?' if est.action == 'come_back' else f'Do you want me to go to the {place}?'
        est.options = [place, 'no']
        est.explanation += ' The place was mentioned in more than a plain command, so I check first.'
    return est


def _decide(speech: SpeechObservation, gesture: GestureObservation, head: HeadPoseObservation,
            locs: Dict[str, Location], human: Pose2D, robot: Pose2D, cfg: dict) -> IntentEstimate:
    dc = cfg['decision']
    keys = list(locs)

    # 1. Stop always wins.
    stops = [(m, c) for m, a, c in (('speech', speech.action, speech.confidence), ('gesture', gesture.gesture, gesture.confidence))
             if a == 'stop' and c >= dc['stop_min_confidence']]
    if stops:
        return IntentEstimate('stop', confidence=max(c for _, c in stops), decision=EXECUTE,
                              explanation=f'Stop from {" and ".join(m for m, _ in stops)}: stopping is always obeyed.')

    speech_ok = _usable_speech(speech, cfg)
    gesture_action = (GESTURE_ACTIONS.get(gesture.gesture) if gesture.available
                      and gesture.confidence >= dc['gesture_action_min_confidence'] else None)

    # 2. Motion commands that need no destination choice.
    if speech_ok and speech.action in MOVE_ACTIONS:
        if gesture_action in OPPOSITE[speech.action] and gesture.confidence >= dc['conflict_min_confidence']:
            return IntentEstimate(speech.action, confidence=speech.confidence, decision=CLARIFY,
                                  conflicts=['speech_vs_gesture_action'],
                                  explanation=f'Speech says "{ACTION_TEXT[speech.action]}" but the gesture says '
                                              f'"{ACTION_TEXT[gesture_action]}".',
                                  question=f'Should I {ACTION_TEXT[speech.action]} or {ACTION_TEXT[gesture_action]}?',
                                  options=[ACTION_TEXT[speech.action], ACTION_TEXT[gesture_action]])
        return _motion(speech.action, speech.confidence, 'speech', locs, human, robot, cfg)
    if not speech_ok and gesture_action:
        return _motion(gesture_action, gesture.confidence, 'gesture', locs, human, robot, cfg)

    # 3. Where to go: collect informative modalities.
    liks, notes = modality_likelihoods(speech, gesture, head, locs, human, cfg)

    has_target_evidence = 'speech' in liks or 'gesture' in liks
    if not has_target_evidence:
        # Low-confidence speech that did name a place: confirm instead of ignoring it.
        if speech.available and speech.action == 'go_to' and speech.target in locs:
            lbl = _label(locs, speech.target)
            return IntentEstimate('go_to', target=speech.target, confidence=speech.confidence, decision=CLARIFY,
                                  explanation=f'Heard "{speech.transcript}" with low confidence ({speech.confidence:.2f}).',
                                  question=f'Did you say {lbl}?', options=[locs[speech.target].label, 'something else'])
        if speech_ok and speech.qualifier == 'several':
            return IntentEstimate('go_to', decision=CLARIFY, confidence=0.0, explanation='One drive goes to one place.',
                                  question='I heard more than one place. Which one? Name just that one.')
        if speech_ok and speech.action == 'go_to':      # "go over there" without pointing
            return IntentEstimate('go_to', decision=CLARIFY, confidence=0.0,
                                  explanation='"There" needs a pointing gesture or a place name.',
                                  question='Where should I go? Point, or name a place.')
        heard = f' "{speech.transcript}"' if speech.available and speech.transcript.strip() else ''
        return IntentEstimate('unknown', decision=REJECT,
                              explanation=(f'Could not understand{heard}.' if heard else 'No instruction received.')
                              + (' ' + ' '.join(notes) if notes else ''),
                              question='Try "go to the kitchen", or point while saying "go to that table".')

    post = posterior(liks, cfg['weights'])
    order = np.argsort(-post, kind="stable")   # ties keep locations.yaml order (the web port does the same)
    best, second = int(order[0]), int(order[1])
    p1, p2 = float(post[best]), float(post[second])

    conflicts, blocking = [], False
    confident = {m: lik for m, (lik, c) in liks.items() if c >= dc['conflict_min_confidence']}
    names = list(confident)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if not _plausible(confident[a], dc['conflict_ratio']) & _plausible(confident[b], dc['conflict_ratio']):
                conflicts.append(f'{a}_vs_{b}')
                blocking |= 'head' not in (a, b)

    est = IntentEstimate('go_to', target=keys[best], confidence=round(p1, 4), candidates=keys,
                         probs=[round(float(p), 4) for p in post],
                         modality_probs={m: [round(float(p), 4) for p in lik] for m, (lik, _) in liks.items()},
                         conflicts=conflicts, goal=list(locs[keys[best]].pose[:2]))
    est.explanation = _explain(liks, post, keys, locs, notes, conflicts)

    if blocking:
        s_top = keys[int(np.argmax(liks['speech'][0]))]
        g_top = keys[int(np.argmax(liks['gesture'][0]))]
        said = speech.transcript.strip().rstrip('.!?')
        est.decision = CLARIFY
        est.question = f'You said "{said}" but pointed toward {_label(locs, g_top)}. Which one?'
        est.options = [locs[s_top].label, locs[g_top].label] if s_top != g_top else [locs[s_top].label]
        return est

    plausible = [keys[i] for i in order if post[i] >= dc['option_min_prob']][:dc['max_options']]
    if not speech_ok:                                  # pointing (and gaze) without a spoken command: confirm first
        est.decision = CLARIFY
        est.question = f'Do you want me to go to {_label(locs, keys[best])}?'
        est.options = [locs[keys[best]].label, 'no']
        return est
    if p1 >= dc['execute_min_posterior'] and p1 - p2 >= dc['execute_min_margin']:
        est.decision = EXECUTE
        return est
    est.decision = CLARIFY
    if len(plausible) > 1:
        est.question = f'Which do you mean: {_join_or([_label(locs, k) for k in plausible])}?'
        est.options = [locs[k].label for k in plausible]
    else:
        est.question = f'Do you mean {_label(locs, keys[best])}?'
        est.options = [locs[keys[best]].label, 'something else']
    return est


def _motion(action: str, confidence: float, source: str, locs: Dict[str, Location], human: Pose2D,
            robot: Pose2D, cfg: dict) -> IntentEstimate:
    mc = cfg['motion']
    if action == 'come_here':
        d = math.dist((human.x, human.y), (robot.x, robot.y))
        f = max(0.0, (d - mc['come_here_stop_distance_m']) / d) if d > 1e-6 else 0.0
        goal = [robot.x + (human.x - robot.x) * f, robot.y + (human.y - robot.y) * f]
    elif action == 'come_back':
        goal = list(locs['home'].pose[:2]) if 'home' in locs else None
    else:
        sgn = 1.0 if action == 'move_forward' else -1.0
        step = mc['step_distance_m'] * sgn
        goal = [robot.x + step * math.cos(robot.heading), robot.y + step * math.sin(robot.heading)]
    return IntentEstimate(action, target='home' if action == 'come_back' else '', confidence=round(confidence, 4),
                          decision=EXECUTE, goal=[round(g, 4) for g in goal] if goal else None,
                          explanation=f'{ACTION_TEXT[action].capitalize()}, from {source} '
                                      f'(confidence {confidence:.2f}).')


def _explain(liks, post, keys, locs, notes, conflicts) -> str:
    parts = []
    for m, (lik, c) in liks.items():
        top = keys[int(np.argmax(lik))]
        parts.append(f'{m.capitalize()} favours {_label(locs, top)} ({float(lik.max()):.0%}, confidence {c:.2f}).')
    best = int(np.argmax(post))
    parts.append(f'Combined: {_label(locs, keys[best])} at {float(post[best]):.0%}.')
    if any('head' in c for c in conflicts):
        parts.append('Gaze disagrees; it is weak evidence, so it only lowers confidence.')
    return ' '.join(parts + notes)
