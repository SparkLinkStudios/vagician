# Hi, speedrunners!
# The stuff you're looking for is down at line 355
# What you're looking at here is a nice, human-readable version of my VAGician program (formatted by Claude I will admit). This improved the performance and cut the program from 1328 lines to only 513.
# Just an example of the raw program:

"""
for i in range(1, n + 1):
    a = _F32(_F32(-half_width) + _F32(_F32(i) * step))
    a = _F32(float(a) + shift)
    if a > _F32(180.0):
        a = _F32(a - _F32(360.0))
    elif a < _F32(-180.0):
        a = _F32(a + _F32(360.0))
    vals.append(a)
vals.sort()
""" # Yeah... this needed to be improved.

import functools
import subprocess

import numpy as np

F32 = np.float32


KEYS = ("W", "A", "S", "D")

MAX_SPEED = F32(150.0)
ACCELERATE = F32(10.0)
FRICTION = F32(4.0)
STOP_SPEED = F32(100.0)
SURFACE_FRICTION = F32(1.0)
TICK_INTERVAL = F32(0.015)
CROUCH_SPEED_SCALE = F32(0.33333333)
DEG_TO_RAD = F32(np.pi) / F32(180.0)


KEY_INPUT = {
    "W": (F32(1), F32(0)),
    "S": (F32(-1), F32(0)),
    "A": (F32(0), F32(-1)),
    "D": (F32(0), F32(1)),
}


PLANE_AXIS_FOR_YAW = {0: 0, 180: 0, -180: 0, 90: 1, -90: 1}

MAX_BRACKET_EXPANSIONS = 10
MAX_BISECTION_STEPS = 64

VIEWSNAP_M_YAW = F32(0.022)
VIEWSNAP_CLICK_COUNTS = (1, 3, 5)
YAW_OFFSETS = (0, 90, 180, 270)

VAG_CHECKER_EXE = "./Monocle-master/monocle_lib/build/vag_checker.exe"



def float32_bits(value):
    return int(F32(value).view(np.uint32))


def shift_by_ulps(value, ulps):
    value = F32(value)
    bits = int(value.view(np.int32))
    bits += ulps if value >= 0 else -ulps     
    return F32(np.int32(bits).view(F32))


def simulate_movement(start_pos, yaw_deg, ticks, key, crouched=False): # This shit can simulate movement in Source down to the single floating-point ULP
    pos_x, pos_y, pos_z = (F32(coord) for coord in start_pos)
    vel_x = vel_y = F32(0.0)

    yaw_rad = F32(yaw_deg) * DEG_TO_RAD
    cos_yaw, sin_yaw = np.cos(yaw_rad), np.sin(yaw_rad)

    forward_move, side_move = KEY_INPUT[key.upper()]
    wish_x = cos_yaw * forward_move + sin_yaw * side_move
    wish_y = sin_yaw * forward_move - cos_yaw * side_move

    wish_speed = np.sqrt(wish_x * wish_x + wish_y * wish_y)
    if wish_speed > 0:
        wish_dir_x = wish_x / wish_speed
        wish_dir_y = wish_y / wish_speed
        wish_speed = wish_speed * MAX_SPEED
    else:
        wish_dir_x = wish_dir_y = wish_speed = F32(0.0)
    wish_speed = min(wish_speed, MAX_SPEED)
    if crouched:
        wish_speed = wish_speed * CROUCH_SPEED_SCALE

    for _ in range(ticks):
        speed = np.sqrt(vel_x * vel_x + vel_y * vel_y)
        if speed >= F32(0.1):
            control = STOP_SPEED if speed < STOP_SPEED else speed
            drop = control * FRICTION * SURFACE_FRICTION * TICK_INTERVAL
            scale = max(F32(0.0), speed - drop) / speed
            vel_x = vel_x * scale
            vel_y = vel_y * scale

        current_speed = float(vel_x) * float(wish_dir_x) + float(vel_y) * float(wish_dir_y)
        add_speed = F32(float(wish_speed) - current_speed)
        if add_speed > 0:
            accel_speed = ACCELERATE * TICK_INTERVAL * wish_speed * SURFACE_FRICTION
            accel_speed = min(accel_speed, add_speed)
            vel_x = vel_x + accel_speed * wish_dir_x
            vel_y = vel_y + accel_speed * wish_dir_y

        pos_x = pos_x + vel_x * TICK_INTERVAL
        pos_y = pos_y + vel_y * TICK_INTERVAL

    return np.array([pos_x, pos_y, pos_z], dtype=F32)


def plane_distance(point, portal_pos, portal_yaw):
    yaw_rad = F32(portal_yaw) * DEG_TO_RAD
    normal_x, normal_y = np.cos(yaw_rad), np.sin(yaw_rad)
    return normal_x * (point[0] - portal_pos[0]) + normal_y * (point[1] - portal_pos[1])


def run_vag_checker(player_pos, entry_portal_pos, entry_portal_rot, exit_portal_pos, exit_portal_rot, exit_placed_last=False, crouched=False):
    numbers = [*player_pos, *entry_portal_pos, *entry_portal_rot, *exit_portal_pos, *exit_portal_rot]
    args = [VAG_CHECKER_EXE, *(f"{number:.9g}" for number in numbers), "--no-project"]
    if exit_placed_last:
        args.append("--orange-last")
    if crouched:
        args.append("--crouched")

    output = subprocess.run(args, capture_output=True, text=True, check=True).stdout.split()
    teleports = int(output[0])
    final_pos = tuple(float(value) for value in output[1:4])
    return teleports, final_pos



def pick_approach_key(distance_after, start_distance, probe_ticks=5, yaw_step=15):
    votes = dict.fromkeys(KEYS, 0)
    total_gain = dict.fromkeys(KEYS, F32(0.0))

    for yaw in range(-45, 45 + 1, yaw_step):
        best_key, best_gain = None, None
        for key in KEYS:
            gain = start_distance - abs(distance_after(F32(yaw), probe_ticks, key))
            total_gain[key] = total_gain[key] + gain
            if best_gain is None or gain > best_gain:
                best_key, best_gain = key, gain
        votes[best_key] += 1

    return max(KEYS, key=lambda key: (votes[key], total_gain[key]))


def find_sign_change_ranges(distance_after, key, start_search_tick, max_search_ticks, yaw_step):
    step = F32(yaw_step)
    yaw_count = int(np.ceil(2 * 45.0 / float(step))) - 1
    yaw_grid = [F32(-45.0) + F32(i) * step for i in range(1, yaw_count + 1)]

    ranges = []
    checked = 0
    for ticks in range(start_search_tick + 1, max_search_ticks):
        previous_yaw = previous_side = None
        for yaw in yaw_grid:
            checked += 1
            side = np.sign(distance_after(yaw, ticks, key))
            if previous_side is not None and side != previous_side:
                ranges.append({"tick": ticks, "key": key, "lo": previous_yaw, "hi": yaw})

            shown_previous = yaw if previous_yaw is None else previous_yaw
            print(f"Testing key {key} tick {ticks:>2} between {float(shown_previous):>6.1f} and {float(yaw):>6.1f} "
                  f"| {len(ranges)} ranges found | {checked:>6} ranges checked", end="\r")
            previous_yaw, previous_side = yaw, side

    return ranges, checked


def bisect_crossing_angles(distance_after, candidate, ulp_offsets):
    ticks, key = candidate["tick"], candidate["key"]
    results = []
    iterations = 0

    for ulp_offset in ulp_offsets:
        low, high = F32(candidate["lo"]), F32(candidate["hi"])
        low_dist = distance_after(low, ticks, key, ulp_offset)
        high_dist = distance_after(high, ticks, key, ulp_offset)

        for _ in range(MAX_BRACKET_EXPANSIONS):
            if np.sign(low_dist) * np.sign(high_dist) <= 0:
                break
            width = high - low
            if abs(low_dist) < abs(high_dist):
                high, high_dist = low, low_dist
                low = low - width
                low_dist = distance_after(low, ticks, key, ulp_offset)
            else:                                    
                low, low_dist = high, high_dist
                high = high + width
                high_dist = distance_after(high, ticks, key, ulp_offset)
        if np.sign(low_dist) * np.sign(high_dist) > 0:
            continue                                  

        for _ in range(MAX_BISECTION_STEPS):
            mid = low + (high - low) * F32(0.5)
            if mid == low or mid == high:
                break
            mid_dist = distance_after(mid, ticks, key, ulp_offset)
            if mid_dist == 0:
                low = high = mid
                low_dist = high_dist = mid_dist
                break
            if np.sign(mid_dist) == np.sign(low_dist):
                low, low_dist = mid, mid_dist
            else:
                high, high_dist = mid, mid_dist
            iterations += 1

        if abs(low_dist) <= abs(high_dist):
            best_angle, residual = low, low_dist
        else:
            best_angle, residual = high, high_dist

        results.append({"tick": ticks, "key": key, "ulp": ulp_offset, "angle": best_angle, "residual": residual})
        print(f"For tick {ticks:>2} holding {key:>1} on ULP:{ulp_offset:>4} | "
              f"Found angle {float(best_angle):>12.9g} with residual {float(residual):>14.6e}", end="\r")

    return results, iterations


def find_vag_angles(simulate, check_vag, player_pos, entry_portal_pos, entry_portal_yaw, *,
                    ulp_range, signed_ulps, max_search_ticks, start_search_tick, coarse_yaw_step):

    portal_pos = np.asarray(entry_portal_pos, dtype=F32)
    portal_yaw = F32(entry_portal_yaw)
    start_pos = np.asarray(player_pos, dtype=F32)

    yaw_int = int(round(float(portal_yaw)))
    if yaw_int not in PLANE_AXIS_FOR_YAW:
        raise ValueError(f"entry portal yaw must be 0, 90, 180 or -90 (got {yaw_int})")
    plane_axis = PLANE_AXIS_FOR_YAW[yaw_int]

    def distance_after(yaw, ticks, key, ulp_offset=0):
        pos = simulate(F32(yaw), ticks, key)
        if ulp_offset:
            pos[plane_axis] = shift_by_ulps(pos[plane_axis], ulp_offset)
        return plane_distance(pos, portal_pos, portal_yaw)

    print("Determining which direction to hold...")
    start_distance = abs(plane_distance(start_pos, portal_pos, portal_yaw))
    approach_key = pick_approach_key(distance_after, start_distance)
    print(approach_key)

    print(f"Finding candidates ranges for keys: {approach_key}...")
    ranges, ranges_checked = find_sign_change_ranges(
        distance_after, approach_key, start_search_tick, max_search_ticks, coarse_yaw_step)
    print(f"Found {len(ranges)} candidate range(s) of {ranges_checked} total tested" + " " * 40)

    print("Finding candidate angles...")
    ulp_offsets = range(-ulp_range, ulp_range if signed_ulps else 10)
    hits = []
    total_iterations = 0
    for candidate_range in ranges:
        range_hits, iterations = bisect_crossing_angles(distance_after, candidate_range, ulp_offsets)
        hits += range_hits
        total_iterations += iterations

    best_per_angle = {}
    for hit in hits:
        angle_id = (hit["key"], int(hit["tick"]), float32_bits(hit["angle"]))
        known = best_per_angle.get(angle_id)
        if known is None or abs(hit["residual"]) < abs(known["residual"]):
            best_per_angle[angle_id] = hit
    hits = list(best_per_angle.values())
    print(f"Found {len(hits)} candidate angle(s) after {total_iterations} total search iterations" + " " * 40)

    print("Checking for VAG...")
    for hit in hits:
        position = simulate(hit["angle"], hit["tick"], hit["key"])
        hit["vag"], _ = check_vag(position)
        print(f"Testing for VAG on tick {hit['tick']:>2} holding {hit['key']:>1} at ULP:{hit['ulp']:>4} "
              f"with angle {float(hit['angle']):>12.9g}. Cumulative teleports: {hit['vag']:>2}", end="\r")

    return hits





def angles_with_same_position(hit, simulate, cap=5000):
    def position_at(yaw):
        return simulate(yaw, hit["tick"], hit["key"]).tobytes()

    center = F32(hit["angle"])
    reference = position_at(center)

    below, above = [], []
    for neighbours, direction in ((below, -np.inf), (above, np.inf)):
        yaw = center
        while len(neighbours) < cap:
            yaw = np.nextafter(yaw, F32(direction))
            if position_at(yaw) != reference:
                break
            neighbours.append(yaw)

    run = below[::-1] + [center] + above
    middle = len(run) // 2
    order = sorted(range(len(run)), key=lambda i: abs(i - middle))
    return [run[i] for i in order]


def viewsnap_for_angle(abs_angle):
    abs_angle = F32(abs_angle)
    fallback = None

    for clicks in VIEWSNAP_CLICK_COUNTS:
        clicks_f32 = F32(clicks)
        estimate = F32(abs_angle / F32(clicks_f32 * VIEWSNAP_M_YAW))

        candidates = [estimate]
        up = down = estimate
        for _ in range(8):
            up = np.nextafter(up, F32(np.inf))
            down = np.nextafter(down, F32(-np.inf))
            candidates += [up, down]

        exact_matches = sorted({s for s in candidates if F32(F32(s * VIEWSNAP_M_YAW) * clicks_f32) == abs_angle})
        if exact_matches:
            return clicks, exact_matches, True
        if fallback is None:
            fallback = (clicks, [estimate])

    return fallback[0], fallback[1], False


def viewsnap_yaw(sensitivity, clicks, turn_left, start_yaw=F32(0.0)):
    turn = F32(F32(F32(sensitivity) * VIEWSNAP_M_YAW) * F32(clicks))
    return F32(F32(start_yaw) + (turn if turn_left else -turn))


def try_viewsnap(turn, start_yaw, hold_key, result, simulate, check_vag, stance):
    turn_left = turn > F32(0.0)
    clicks, sensitivities, exact = viewsnap_for_angle(F32(abs(turn)))
    sensitivity = sensitivities[0]

    yaw = viewsnap_yaw(sensitivity, clicks, turn_left, start_yaw)
    reproduces_vag = check_vag(simulate(yaw, result["tick"], hold_key))[0] == -1
    print(f"Validating viewsnap with params {clicks:>3} {sensitivity:>11.6f} {exact:>5}: {reproduces_vag}         ",
          end="\r")
    if not reproduces_vag:
        return None

    direction = "left" if turn_left else "right"
    return f"{sensitivity:>11.6f} 1 click {direction:>5}, hold {hold_key} while {stance}"



if __name__ == "__main__":
    # INITIAL CONDITIONS

    # Portal color does not matter for VAG, but portal order does!
    # To get your accurate position, use console command 'getpos 2' while completely still.
    # Entry and exit portal positions and rotations can be retrieved via spt_print_portals

    player_startpos =   (36.94499588, 264.84405518, 851.93127441)
    entry_portal_pos =  (32, 256, 906)
    entry_portal_yaw =  F32(90)
    portal_2_pos =      (-254.672623, -344.647003, -448)
    portal_2_rot =      (90, -33.8329201, 0)

    # The last portal placed. 0 = entry portal, 1 = exit portal
    last_portal =       1

    # Whether to check standing, crouched, or both. Crouched VAGs take much longer to find.
    check_standing =    1
    check_crouched =    1

    # SIM CONFIG
    # max_search_ticks          Maximum number of ticks to search for VAG after.
    #                           Increase if you get 0 candidate ranges.
    #
    # start_search_tick         Start searching after this tick.
    #                           Useful if you're trying to find a VAG starting far from the portal without extra processing.
    #
    # coarse_angle_step         VAGician finds candidate ranges by stepping over this increment angle and looking for sign changes.
    #                           Increasing this can find more VAG options but will take longer.
    #
    # ulps                      How many ULPs away from the plane of the portal to search.
    #                           Increasing this can find more VAG angles but will take significantly longer.
    #
    # signed_ulps               Whether to check negative ULPs (in front of the portal plane).
    #                           1 = yes, 0 = no
    #
    # max_crouched_ticks        Maximum number of ticks to check while crouched.
    #                           Crouching is 1/3 the speed of walking, so this should be roughly 3x max_search_ticks.

    max_search_ticks =      20
    start_search_tick =     1
    coarse_angle_step =     0.1
    ulps =                  100
    signed_ulps =           1
    max_crouched_ticks =    60

    entry_portal_rot = (0.0, float(entry_portal_yaw), 0.0)
    exit_portal_rot = tuple(float(angle) for angle in portal_2_rot)

    print("====== VAGician ======")
    print("------ By Proxy ------")
    print(f"Player start pos: {player_startpos}")
    print(f"Portal pos: {entry_portal_pos}")
    print(f"Portal angle: {entry_portal_yaw}")
    print("\n")

    stance_tools = {
        crouched: (
            functools.partial(simulate_movement, player_startpos, crouched=crouched),
            functools.partial(run_vag_checker,
                              entry_portal_pos=entry_portal_pos, entry_portal_rot=entry_portal_rot,
                              exit_portal_pos=portal_2_pos, exit_portal_rot=exit_portal_rot,
                              exit_placed_last=(last_portal == 1), crouched=crouched),
        )
        for crouched in (False, True)
    }

    stances_to_search = []
    if check_standing:
        stances_to_search.append((False, max_search_ticks))
    if check_crouched:
        stances_to_search.append((True, max_crouched_ticks))


    all_hits = []
    for crouched, max_ticks in stances_to_search:
        simulate, check_vag = stance_tools[crouched]
        print(f"Searching {'crouched' if crouched else 'standing'}..." + " " * 80)
        hits = find_vag_angles(
            simulate, check_vag, player_startpos, entry_portal_pos, entry_portal_yaw,
            ulp_range=ulps, signed_ulps=bool(signed_ulps), max_search_ticks=max_ticks,
            start_search_tick=start_search_tick, coarse_yaw_step=coarse_angle_step)
        for hit in hits:
            hit["crouched"] = crouched
        all_hits += hits

    print("=" * 103)
    print(f"Found {len(all_hits)} candidate angles")

    unique_vags = {}
    for hit in all_hits:
        if hit["vag"] == -1:
            angle_id = (hit["crouched"], hit["key"], int(hit["tick"]), float32_bits(hit["angle"]))
            unique_vags.setdefault(angle_id, hit)
    vag_results = sorted(unique_vags.values(), key=lambda hit: (int(hit["tick"]), hit["crouched"]))
    print(f"{len(vag_results)} resulted in VAG")


    if vag_results:
        print("Validating viewsnap angles...")
    viewsnappable = []
    for result in vag_results:
        simulate, check_vag = stance_tools[result["crouched"]]
        for yaw in angles_with_same_position(result, simulate):
            clicks, sensitivities, exact = viewsnap_for_angle(F32(abs(yaw)))
            turn_left = yaw > F32(0.0)
            snapped_yaw = viewsnap_yaw(sensitivities[0], clicks, turn_left)
            if check_vag(simulate(snapped_yaw, result["tick"], result["key"]))[0] == -1:
                result["angle"] = yaw
                viewsnappable.append(result)
                break
    vag_results = viewsnappable

    report = ""
    tested_viewsnaps = 0
    valid_viewsnaps = 0

    for result in vag_results:
        simulate, check_vag = stance_tools[result["crouched"]]
        stance = "crouched" if result["crouched"] else "standing"

        first_key = KEYS.index(result["key"])
        hold_keys = [KEYS[(first_key + i) % len(KEYS)] for i in range(len(KEYS))]

        attempts = []
        for hold_key, yaw_offset in zip(hold_keys, YAW_OFFSETS):
            target_yaw = result["angle"] + yaw_offset
            if target_yaw > 180:
                target_yaw += -360
            attempts.append(try_viewsnap(target_yaw, F32(0.0), hold_key, result, simulate, check_vag, stance))
        options_from_yaw_0 = [option for option in attempts if option]
        tested_viewsnaps += len(attempts)
        valid_viewsnaps += len(options_from_yaw_0)

        entry_yaw = F32(entry_portal_yaw)
        attempts = []
        for hold_key, yaw_offset in zip(hold_keys, YAW_OFFSETS):
            target_yaw = F32(result["angle"] + yaw_offset)
            turn = F32(target_yaw - entry_yaw)
            if turn > 180:
                turn = F32(turn - 360)
            if turn < -180:
                turn = F32(turn + 360)
            attempts.append(try_viewsnap(turn, entry_yaw, hold_key, result, simulate, check_vag, stance))
        options_from_qce = [option for option in attempts if option]
        tested_viewsnaps += len(attempts)
        valid_viewsnaps += len(options_from_qce)

        header = f" - At tick {result['tick']} and angle {str(F32(result['angle'])):>11} | Viewsnap from yaw 0: "
        indent = " " * header.index("|")
        next_option = "\n" + indent + "|" + " " * len(" Viewsnap from yaw 0: ")
        report += header + next_option.join(options_from_yaw_0)
        report += "\n" + indent + "| Viewsnap from QCE  : " + next_option.join(options_from_qce)
        report += "\n"

    if not vag_results:
        report = "No VAG angles found"

    print(f"{valid_viewsnaps:>3} / {tested_viewsnaps:>3} viewsnap angles validated" + " " * 60)
    print(report)