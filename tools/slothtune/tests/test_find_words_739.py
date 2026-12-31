"""Decision 739: Start here's box knows more of the words students type.

517 ways a student might type one of the 48 problems, written in five sets. The box as it was put the right
problem first for 391 of them, among the first three for 468, and did not list it at all for 33. The words
and the two-and-three-word phrases those needed were added a set at a time: now 472 first, 514 among the
first three, 1 not listed.

Each set was scored before its own words were added, which is the honest measure of what the list does for
a phrasing it has never seen. The third set, after the words of the first two: 79 of 105 first before and
after. The fourth, after three sets: 82 to 84 of 107 first, 101 to 99 among the first three. The fifth,
after four: 81 to 90 of 107 first, 98 to 105 among the first three. A word list knows what it has been
taught; it only began to carry over once it held some four hundred phrasings.

The table is also a guard. A word added for one phrasing cost another its place a dozen times while these
were added ("spin" for a wheel that runs backwards took "wheels spin in place" from the wheels that slip,
"lost" for the radio took "robot lost power" from the battery). So a phrasing that finds its problem first
must stay among the first three, one that is listed must stay listed, and the counts have floors."""

import unittest

from slothtune import diagnose as D
from slothtune import findproblem as F

# The place the right problem had when this was written (1 = first, 0 = not listed) | what was typed | the
# problems that are a right answer.
TYPED = """
1 | laptop wont talk to the robot | no_comms
1 | no connection | no_comms
1 | ds wont connect | no_comms
1 | robot not showing up on driver station | no_comms
1 | comms light is red | no_comms
1 | cant ping the rio | no_comms
1 | wifi not connecting to robot | no_comms
1 | it worked at comp but not at school | after_event
1 | code wont upload | wont_deploy
1 | deploy fails | wont_deploy
1 | build error | wont_deploy
1 | cant push code | wont_deploy
1 | robot code light is red | no_robot_code
1 | code keeps crashing | no_robot_code
1 | code wont start | no_robot_code
1 | exception on startup | no_robot_code
1 | enable button greyed out | wont_enable
1 | wont let me enable | wont_enable
1 | robot disables itself | comms_drops wont_enable cuts_out
1 | lost comms mid match | comms_drops
1 | lag | jerky comms_drops
1 | robot is laggy | jerky comms_drops
1 | connection cuts in and out | comms_drops
1 | robot turned off by itself | cuts_out hit_wall
1 | robot died | nothing_moves cuts_out hit_wall
1 | voltage drops | cuts_out
1 | battery voltage low | cuts_out
2 | robot restarts when we drive fast | cuts_out
1 | lost power after a collision | hit_wall
1 | breaker tripped | no_comms nothing_moves cuts_out
1 | robot shuts down when it gets hit | hit_wall
1 | robot drives the wrong direction | robot_wrong_direction
1 | forward is backward | robot_wrong_direction
2 | controls are flipped | robot_wrong_direction
1 | left and right are swapped | robot_wrong_direction
1 | robot goes sideways when i push forward | drives_sideways
2 | one wheel is spinning the wrong way | wheel_backwards
1 | wheels fight each other | wheel_backwards
3 | wheels make an x | pod_wrong_direction wheel_backwards
1 | one wheel is crooked | pod_wrong_direction
2 | wheel not straight | pod_wrong_direction
2 | wheels dont line up | pod_wrong_direction pod_drifts
1 | robot wont go straight | wont_drive_straight
1 | pulls to the left | wont_drive_straight
1 | robot veers | wont_drive_straight
2 | robot keeps turning | wont_drive_straight creeps_when_idle
1 | robot moves on its own | creeps_when_idle
1 | robot drifts when im not touching anything | creeps_when_idle
1 | too sensitive | twitchy
1 | hard to drive slow | twitchy
1 | robot is jumpy | twitchy jerky
1 | stuttering when driving | jerky cuts_out
1 | not fast enough | robot_slow
1 | robot feels sluggish | robot_slow
1 | slow acceleration | robot_slow
1 | wheels spin out | wheel_slip
1 | burning out the carpet | wheel_slip
1 | module wobbles | pod_oscillates
1 | wheel jitters | pod_oscillates
1 | module vibrating | pod_oscillates
1 | module doesnt turn | pod_not_moving
2 | steering motor not working | pod_not_moving motor_dead
3 | wheel stuck pointing one way | pod_not_moving
1 | field oriented not working | field_relative_wrong always_robot_centric
2 | field centric is off by 90 | field_relative_wrong
3 | forward changes when the robot turns | always_robot_centric
1 | heading is wrong | field_relative_wrong gyro
1 | gyro not resetting | gyro
1 | robot thinks it is facing the wrong way | field_relative_wrong gyro
1 | wheels off after turning it back on | wrong_after_restart
1 | worked yesterday, now the wheels are wrong | pod_wrong_direction wrong_after_restart
1 | robot almost flipped | robot_tips
1 | tippy | robot_tips
1 | auto is off | auto_inaccurate
1 | auto doesnt go to the right place | auto_inaccurate
1 | autonomous misses the piece | auto_inaccurate
1 | auto does nothing | auto_skips_step auto_first_run
1 | auto didnt shoot | auto_skips_step
1 | auto only works the second time | auto_first_run
1 | pathplanner not following path | auto_inaccurate
1 | motor wont turn | motor_dead
1 | motor dead | motor_dead
1 | motor is weak | motor_hot motor_dead
1 | motor smells | motor_hot
1 | motor burning | motor_hot
1 | neo is really hot | motor_hot
1 | spark max blinking | motor_dead can_errors
1 | grinding sound | new_noise
1 | clicking noise | new_noise
1 | weird noise from the gearbox | new_noise
1 | squeaking | new_noise
1 | something is rattling | new_noise
1 | arm goes to the wrong angle | mechanism_off
1 | elevator doesnt reach the top | mechanism_off
1 | arm overshoots | mechanism_shaky
1 | arm bounces | mechanism_shaky
1 | elevator oscillates | mechanism_shaky
1 | arm droops | mechanism_sags
1 | arm slowly falls | mechanism_sags
1 | shooter not up to speed | mechanism_off
1 | intake not grabbing | intake_jams
1 | game piece gets stuck | intake_jams
1 | ball stuck in intake | intake_jams
1 | rollers not spinning | motor_dead intake_jams
1 | shots go everywhere | shots_vary
1 | shooting too high sometimes | shots_vary
1 | cant score consistently | shots_vary
1 | can errors | can_errors
1 | device not found on can | can_errors
1 | spark not showing up | can_errors
1 | motor controller disconnected | can_errors
1 | encoder not counting | drive_encoder
1 | odometry is wrong | auto_inaccurate drive_encoder gyro camera
1 | limit switch not triggering | switch_wrong
1 | sensor always says true | switch_wrong
1 | camera feed is black | camera
1 | vision not working | camera
1 | photonvision cant see tags | camera
3 | limelight not connecting | camera
1 | button does the wrong thing | button_wrong
1 | xbox controller not responding | button_wrong
1 | trigger doesnt work | button_wrong
1 | leds not turning on | leds_dark
1 | lights stuck on one color | leds_dark
1 | works in simulation but not real life | sim_ok_robot_wrong
1 | one module is faster than the others | gear_ratio
1 | robot wont connect to laptop | no_comms
1 | driver station cant find robot | no_comms
1 | no robot communication | no_comms
1 | radio light is off | no_comms
1 | ethernet not working | no_comms
1 | cant get on the robot wifi | no_comms
1 | code wont build | wont_deploy
1 | deploy keeps failing | wont_deploy
1 | gradle error | wont_deploy
1 | no robot code | no_robot_code
1 | robot code keeps restarting | no_robot_code
1 | null pointer exception | no_robot_code
1 | cant enable the robot | wont_enable
1 | estop wont clear | wont_enable
1 | keeps dropping connection | comms_drops
1 | disconnects when we hit something | comms_drops hit_wall
1 | robot freezes for a second | jerky comms_drops cuts_out
1 | connection is spotty | comms_drops
1 | robot browning out | cuts_out
1 | rio rebooted | cuts_out
1 | battery dying quickly | cuts_out
1 | everything shut off | cuts_out hit_wall
1 | robot shut off after we rammed the wall | hit_wall
1 | main breaker popped | no_comms nothing_moves cuts_out
1 | enabled but wheels dont move | nothing_moves
1 | nothing happens when i enable | nothing_moves
2 | motors not responding | motor_dead nothing_moves
2 | drives backwards | robot_wrong_direction
1 | stick left makes it go right | robot_wrong_direction
1 | turning is reversed | robot_wrong_direction
1 | strafes instead of going forward | drives_sideways
1 | wheel turning backward | wheel_backwards
1 | front left wheel points sideways | pod_wrong_direction
1 | wheels are not aligned | pod_wrong_direction pod_drifts
1 | module offset is wrong | pod_wrong_direction
1 | wheel angle is off | pod_wrong_direction
1 | robot curves to the right | wont_drive_straight
1 | doesnt drive straight | wont_drive_straight
1 | drifts while driving | drives_sideways wont_drive_straight
1 | robot rolls by itself | creeps_when_idle
1 | keeps moving after i let go | creeps_when_idle
1 | really touchy controls | twitchy
3 | jerks when starting | jerky
1 | choppy driving | jerky
1 | robot too slow | robot_slow
1 | top speed is low | robot_slow
1 | tires slipping on carpet | wheel_slip
1 | wheels peel out | wheel_slip
1 | module is shaking | pod_oscillates
1 | steering buzzes | pod_oscillates
1 | module wont rotate | pod_not_moving
1 | pod doesnt steer | pod_not_moving
1 | steering is delayed | pod_slow
1 | field relative is backwards | field_relative_wrong
2 | not field oriented | always_robot_centric
1 | gyro drifts | gyro
2 | gyro reads zero | gyro
2 | robot facing wrong direction on dashboard | field_relative_wrong gyro
1 | wheels wrong after reboot | wrong_after_restart
1 | robot fell on its side | robot_tips
1 | robot does wheelies | robot_tips
1 | robot leans when stopping | robot_tips
1 | auto ends up in the wrong place | auto_inaccurate
1 | auto path is off by a foot | auto_inaccurate
1 | auto stops halfway | auto_inaccurate auto_skips_step
1 | auto skipped the intake | auto_skips_step
1 | auto doesnt run the first time | auto_first_run
1 | motor not running | motor_dead
1 | motor barely moves | motor_dead
1 | motor overheating | motor_hot
1 | motor too hot to touch | motor_hot
1 | loud grinding | new_noise
1 | new rattle | new_noise
1 | chain is skipping | new_noise
1 | arm wont hold position | mechanism_sags
1 | elevator slides down | mechanism_sags
1 | arm misses its target | mechanism_off
1 | elevator goes too far | mechanism_off mechanism_shaky
1 | arm is wobbly | mechanism_shaky
1 | shooter speed surges | mechanism_shaky
1 | intake keeps jamming | intake_jams
1 | cant pick up game pieces | intake_jams
1 | piece falls out of the intake | intake_jams
1 | shots are all over the place | shots_vary
1 | shooter is inconsistent | shots_vary
1 | shooting short | mechanism_off shots_vary
1 | can bus is down | can_errors
1 | controllers missing from can | can_errors
1 | sparks dropping off the bus | can_errors
1 | drive encoder wrong | drive_encoder
1 | distance reads zero | drive_encoder
1 | limit switch stuck on | switch_wrong
1 | beam break not working | switch_wrong
1 | no camera image | camera
1 | apriltag pose is wrong | camera
1 | camera not calibrated | camera
1 | buttons mapped wrong | button_wrong
1 | controller unplugged | button_wrong
1 | a button does nothing | button_wrong
1 | led strip is dark | leds_dark
1 | leds show the wrong pattern | leds_dark
1 | fine in sim, broken on the real robot | sim_ok_robot_wrong
1 | one corner seems faster | gear_ratio
1 | back at our shop it wont connect | after_event
1 | worse as the match goes on | pod_drifts
1 | path bends when rotating | skew_when_rotating
1 | robot is offline | no_comms
1 | cant reach the roborio | no_comms
1 | no link to the robot | no_comms
1 | laptop says no robot | no_comms
1 | the radio isnt connecting | no_comms
1 | usb cable doesnt connect | no_comms
1 | code doesnt compile | wont_deploy
1 | deploy timed out | wont_deploy
1 | cant upload the code | wont_deploy
1 | program crashed | no_robot_code
1 | robot code red | no_robot_code
1 | code stops running | no_robot_code
1 | enable does nothing | wont_enable nothing_moves
1 | stuck disabled | wont_enable
2 | comms keep cutting out | comms_drops
1 | robot loses connection randomly | comms_drops
1 | high latency | jerky comms_drops
1 | packet loss | jerky comms_drops
1 | robot lost power | cuts_out hit_wall
1 | everything resets when we accelerate | cuts_out
1 | low voltage warning | cuts_out
1 | robot powered off in the middle of a match | cuts_out hit_wall
1 | went dead after a hard hit | hit_wall
1 | wheels dont spin when enabled | motor_dead nothing_moves
1 | robot just sits there | nothing_moves
1 | robot goes the opposite way | robot_wrong_direction
1 | joystick is inverted | robot_wrong_direction button_wrong
1 | pushing forward makes it go sideways | drives_sideways
1 | a wheel is fighting the rest | wheel_backwards
1 | back right module is turned 90 degrees | pod_wrong_direction
1 | wheels are toed in | pod_wrong_direction
1 | swerve offsets are off | pod_wrong_direction
2 | robot arcs when driving forward | wont_drive_straight
0 | it spins when i only push forward | wont_drive_straight
1 | robot crawls with no input | creeps_when_idle
1 | sticks centered but it still moves | creeps_when_idle
1 | way too twitchy | twitchy
1 | cant make small movements | twitchy
1 | robot lurches | jerky
1 | stop and go driving | jerky
1 | robot hesitates | jerky
1 | max speed too low | robot_slow
1 | takes forever to get going | robot_slow
1 | wheels break loose | wheel_slip
1 | no grip | wheel_slip
1 | pod is twitching | pod_oscillates
1 | module hums | pod_oscillates
1 | wheel wont steer | pod_not_moving
1 | steering lags behind | pod_slow
1 | slow to turn the wheels | pod_slow
4 | driver forward is wrong | field_relative_wrong
1 | robot centric only | always_robot_centric
1 | gyro is not calibrated | gyro
1 | yaw is wrong | field_relative_wrong gyro
1 | navx not detected | gyro
1 | after a power cycle the wheels point wrong | pod_wrong_direction wrong_after_restart
1 | robot tipped | robot_tips
3 | robot rocks back and forth | robot_tips
1 | top heavy | robot_tips
1 | auto overshoots | auto_inaccurate
1 | auto ends short | auto_inaccurate
1 | auto drifts off the path | auto_inaccurate
1 | named command didnt run | auto_skips_step
1 | auto skipped shooting | auto_skips_step
1 | auto fails the first time after boot | auto_first_run
1 | motor doesnt spin | motor_dead
1 | motor runs rough | motor_dead
1 | motor is cooking | motor_hot
1 | motor cuts out when hot | motor_hot
1 | strange noise | new_noise
1 | gears grinding | new_noise
1 | popping sound from the chain | new_noise
1 | arm sinks | mechanism_sags
1 | elevator creeps down | mechanism_sags
1 | lift wont stay up | mechanism_sags
1 | arm stops before its setpoint | mechanism_off
1 | elevator height is wrong | mechanism_off
1 | arm shakes at the top | mechanism_shaky
1 | elevator bounces at the top | mechanism_shaky
1 | flywheel speed hunts | mechanism_shaky
1 | intake stalls | intake_jams
1 | pieces get stuck in the rollers | intake_jams
1 | intake drops the piece | intake_jams
1 | shots land short then long | shots_vary
1 | every shot is different | shots_vary
1 | can faults | can_errors
1 | a spark max dropped off can | can_errors
1 | controller not on the bus | can_errors
1 | wheel encoder reads nothing | drive_encoder
1 | velocity is always zero | drive_encoder
1 | limit switch reads backwards | switch_wrong
1 | beam break always tripped | switch_wrong
3 | camera wont connect | camera
1 | no tags detected | camera
1 | pose estimate jumps | auto_inaccurate camera
1 | wrong button | button_wrong
1 | gamepad not detected | button_wrong
1 | stick does nothing | button_wrong
1 | leds are off | leds_dark
1 | led strip frozen | leds_dark
1 | sim works robot doesnt | sim_ok_robot_wrong
1 | one module has a different gear ratio | gear_ratio
1 | home from the event and it wont connect | after_event
1 | modules get out of line as the match goes on | pod_drifts
1 | robot slides sideways when it rotates | skew_when_rotating
1 | we have no comms | no_comms
1 | robot not on the network | no_comms comms_drops
1 | cant ping the robot | no_comms
1 | ethernet doesnt work | no_comms
1 | deploy fails every time | wont_deploy
1 | code wont go onto the robot | wont_deploy
1 | code crashed on startup | no_robot_code
1 | robot wont enable | wont_enable
1 | enable button is grayed out | wont_enable
1 | we keep dropping out | comms_drops
3 | controls feel delayed | jerky comms_drops
1 | roborio rebooted | cuts_out
1 | robot browned out | cuts_out
1 | battery voltage drops really low | cuts_out
1 | robot shut down when we pushed another robot | cuts_out hit_wall
1 | stopped working after we got hit | hit_wall
1 | crashed into the wall and now its dead | hit_wall
1 | enabled but wheels do nothing | nothing_moves
1 | nothing happens when i move the sticks | nothing_moves button_wrong
2 | one motor isnt working | motor_dead
1 | motor stalls | motor_hot motor_dead
1 | goes left when i push forward | drives_sideways
2 | one wheel is going the wrong way | wheel_backwards
1 | front left wheel spins backwards | wheel_backwards
1 | wheels arent pointing straight | pod_wrong_direction
1 | one module is off by a few degrees | pod_wrong_direction
1 | robot pulls to the left | wont_drive_straight
1 | cant drive in a straight line | wont_drive_straight
1 | robot drifts when nobody is driving | creeps_when_idle
1 | wont hold still | creeps_when_idle
1 | hard to line up precisely | twitchy
1 | driving feels jerky | jerky
1 | robot stutters when driving | jerky cuts_out
1 | robot is too slow | robot_slow
1 | acceleration is bad | robot_slow wheel_slip
1 | tires slipping on the carpet | wheel_slip
1 | wheels spin in place | wheel_slip
1 | module is vibrating | pod_oscillates
1 | one swerve module isnt rotating | pod_not_moving
2 | wheels take a while to point the right way | pod_slow
2 | field oriented drive is wrong | field_relative_wrong
1 | forward isnt away from me | field_relative_wrong
1 | field relative doesnt work | field_relative_wrong always_robot_centric
1 | heading resets | wrong_after_restart gyro
4 | angle reads wrong | mechanism_off gyro
1 | everything is wrong after rebooting | wrong_after_restart
1 | robot almost tipped over | robot_tips
1 | auto misses the target | auto_inaccurate
1 | path following is off | auto_inaccurate
1 | auto ends up in the wrong spot | auto_inaccurate
1 | auto doesnt shoot | auto_skips_step
1 | first auto run never works | auto_first_run
1 | motor is too hot to touch | motor_hot
1 | motor smells like burning | motor_hot
1 | weird sound | new_noise
1 | clicking noise when driving | new_noise
1 | gearbox is loud | new_noise
1 | arm falls down | mechanism_sags
1 | elevator wont hold position | mechanism_sags
1 | arm droops when disabled | mechanism_sags
1 | arm doesnt reach the setpoint | mechanism_off
1 | shooter isnt getting up to speed | mechanism_off
1 | arm oscillates | mechanism_shaky
1 | wrist is jittery | mechanism_shaky
1 | intake is jammed | intake_jams
1 | cant pick up the ball | intake_jams
1 | some shots go high some go low | shots_vary
1 | can bus errors | can_errors
1 | spark max not showing in the hardware client | can_errors
1 | device missing from can | can_errors
1 | limit switch doesnt trigger | switch_wrong
1 | sensor stuck on | switch_wrong
1 | camera is not working | camera
1 | apriltags not being seen | camera
1 | vision is laggy | camera
1 | buttons are mapped wrong | button_wrong
1 | controller isnt recognized | button_wrong
1 | a button does the wrong thing | button_wrong
1 | lights wont turn on | leds_dark
1 | led colors are wrong | leds_dark
1 | works in the simulator but not in real life | sim_ok_robot_wrong
1 | robot goes farther than the code says | auto_inaccurate gear_ratio drive_encoder
1 | speed doesnt match what we commanded | robot_slow gear_ratio drive_encoder
1 | nothing works at the competition | after_event
1 | wheels slowly go out of alignment | pod_drifts
1 | modules drift during the match | pod_drifts
1 | robot curves when spinning and driving | skew_when_rotating
1 | translation skews while rotating | skew_when_rotating
1 | radio wont link up | no_comms
1 | robot is not connected | no_comms
1 | communications light is off | no_comms
2 | cant get the code on | wont_deploy
1 | build failed | wont_deploy
1 | deploying takes forever and then fails | wont_deploy
1 | robot code keeps crashing | no_robot_code
1 | no code light | no_robot_code
1 | code throws an error at startup | no_robot_code
1 | it disables itself | comms_drops wont_enable cuts_out
2 | robot disconnects during matches | comms_drops
2 | comms flicker | comms_drops
2 | we lost connection twice | comms_drops
1 | rio keeps restarting | cuts_out
1 | voltage dips | cuts_out
3 | robot dies when we go full speed | cuts_out
2 | lights flicker when driving | cuts_out leds_dark
1 | dead after a collision | hit_wall
1 | robot stopped after ramming the wall | hit_wall
1 | enabled and nothing happens | nothing_moves
1 | no motors run | motor_dead nothing_moves
1 | a motor wont turn | motor_dead
1 | motor is twitching but not spinning | motor_dead
1 | motor sounds rough | motor_dead new_noise
2 | everything is backwards | robot_wrong_direction
1 | robot turns the wrong way | robot_wrong_direction
1 | strafes when i push forward | drives_sideways
1 | one wheel is reversed | wheel_backwards
1 | a wheel fights the others | wheel_backwards
1 | wheel angles are wrong | pod_wrong_direction
1 | modules arent aligned | pod_wrong_direction pod_drifts
2 | robot veers right | wont_drive_straight
1 | drifts off to one side | drives_sideways wont_drive_straight
1 | robot moves by itself | creeps_when_idle
1 | keeps rolling after i let go | creeps_when_idle
1 | controls are too touchy | twitchy
2 | robot jerks around | jerky
1 | motion isnt smooth | jerky
1 | not accelerating fast enough | robot_slow
1 | wheels are spinning out | wheel_slip
1 | losing traction | wheel_slip
1 | swerve module shakes | pod_oscillates
1 | wheel wobbles back and forth when steering | pod_oscillates
1 | steering motor is stuck | pod_not_moving motor_dead
1 | modules are slow to turn | pod_slow
1 | field centric is wrong | field_relative_wrong always_robot_centric
2 | forward is not forward | robot_wrong_direction field_relative_wrong
1 | stuck in robot oriented | always_robot_centric
3 | gyro reads wrong | gyro
1 | imu not found | gyro
1 | heading drifts over time | gyro
1 | after restarting the code the wheels are off | pod_wrong_direction wrong_after_restart
1 | robot is tippy | robot_tips
1 | robot fell over | robot_tips
1 | auto goes to the wrong place | auto_inaccurate
2 | auto is inconsistent | auto_inaccurate
1 | autonomous path is off | auto_inaccurate
1 | auto skips a command | auto_skips_step
3 | auto never intakes | auto_skips_step
1 | motor is really warm | motor_hot
1 | new squeak | new_noise
1 | arm wont stay up | mechanism_sags
1 | arm drops when we disable | mechanism_sags
1 | elevator stops short | mechanism_off
1 | elevator shakes | mechanism_shaky
1 | shooter rpm bounces around | mechanism_shaky shots_vary
1 | ball gets stuck in the intake | intake_jams
1 | intake wont pick up | intake_jams
1 | shots are inconsistent | shots_vary
1 | shooter misses sometimes | shots_vary
1 | can error | can_errors
1 | motor controller not found | can_errors
1 | drive encoder is wrong | drive_encoder
1 | distance reading is off | gear_ratio drive_encoder
1 | limit switch is always pressed | switch_wrong
1 | limit switch not working | switch_wrong
1 | camera cant see tags | camera
2 | limelight is offline | camera
1 | vision pose is wrong | camera
1 | wrong buttons | button_wrong
1 | joystick not working | button_wrong
1 | controller is unplugged | button_wrong
1 | leds dont light up | leds_dark
1 | fine in sim broken on the robot | sim_ok_robot_wrong
1 | robot drives twice as far as it should | gear_ratio
1 | top speed doesnt match | robot_slow gear_ratio
1 | broke after the competition | after_event
1 | worked before the event | after_event
1 | wheels get crooked during a match | pod_drifts
1 | wheel alignment gets worse over time | pod_drifts
1 | path curves when we rotate while driving | skew_when_rotating
2 | robot drifts sideways while spinning | skew_when_rotating
"""

FIRST, THREE, MISSING = 472, 514, 1       # as measured when written
ROWS = [tuple(part.strip() for part in line.split("|")) for line in TYPED.strip().splitlines()]


def place(typed, right):
    """Where the first right problem stands in what the box lists: 1 is first, 0 is not listed."""
    return next((n + 1 for n, sid in enumerate(F.find(typed)) if sid in right.split()), 0)


class Table(unittest.TestCase):
    def test_every_row_names_problems_that_exist(self):
        for was, typed, right in ROWS:
            self.assertIn(was, ("0", "1", "2", "3", "4", "5", "6"), typed)
            self.assertTrue(right.split(), typed)
            for sid in right.split():
                self.assertIn(sid, D.BY_ID, typed)

    def test_every_phrasing_is_there_once_as_a_student_types_it(self):
        typed = [row[1] for row in ROWS]
        self.assertEqual(len(typed), len(set(typed)))
        for t in typed:
            self.assertEqual(t, t.lower(), t)
            self.assertNotIn("'", t, t)          # typed fast: no apostrophes (the box drops them anyway)

    def test_every_problem_has_a_phrasing(self):
        named = {sid for _was, _typed, right in ROWS for sid in right.split()}
        self.assertEqual(sorted(named), sorted(D.BY_ID))

    def test_the_counts_written_down_are_the_tables_own(self):
        was = [int(row[0]) for row in ROWS]
        self.assertEqual((was.count(1), sum(1 for w in was if 1 <= w <= 3), was.count(0)), (FIRST, THREE, MISSING))


class Places(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.now = [(int(was), typed, place(typed, right)) for was, typed, right in ROWS]

    def test_most_find_their_problem_first(self):
        first = sum(1 for _was, _typed, now in self.now if now == 1)
        self.assertGreaterEqual(first, FIRST - 8, [t for was, t, now in self.now if was == 1 and now != 1])

    def test_nearly_all_have_it_among_the_first_three(self):
        three = sum(1 for _was, _typed, now in self.now if 1 <= now <= 3)
        self.assertGreaterEqual(three, THREE - 4, [t for was, t, now in self.now if 1 <= was <= 3 and not 1 <= now <= 3])

    def test_hardly_any_are_not_listed(self):
        self.assertLessEqual(sum(1 for _was, _typed, now in self.now if now == 0), MISSING + 2)

    def test_one_that_was_first_is_still_among_the_first_three(self):
        slipped = [(typed, now) for was, typed, now in self.now if was == 1 and not 1 <= now <= 3]
        self.assertEqual(slipped, [])

    def test_one_that_was_listed_is_still_listed(self):
        gone = [typed for was, typed, now in self.now if was and not now]
        self.assertEqual(gone, [])


class Phrases(unittest.TestCase):
    """Two and three words that mean one thing, each of which means something else alone."""

    def test_turned_off_is_power_not_turning(self):
        self.assertEqual(F.terms("robot turned off"), ["shutoff"])
        self.assertEqual(F.find("robot turned off")[:2], ["cuts_out", "hit_wall"])
        self.assertEqual(F.terms("turn it back on"), ["backon"])

    def test_lights_that_wont_turn_on_are_the_leds_not_the_robots_power(self):
        self.assertEqual(F.terms("lights wont turn on"), ["light", "dark"])
        self.assertEqual(F.find("lights wont turn on")[0], "leds_dark")
        self.assertEqual(F.terms("robot wont turn on"), ["poweron"])
        self.assertEqual(F.find("robot wont turn on")[:2], ["no_comms", "nothing_moves"])

    def test_not_fast_is_slow_and_taking_forever_is_too(self):
        for typed in ("not fast enough", "takes forever to get going"):
            self.assertEqual(F.terms(typed), ["slow"], typed)
            self.assertEqual(F.find(typed)[0], "robot_slow", typed)

    def test_flipped_over_and_fell_over_are_tipping(self):
        for typed in ("robot flipped over", "robot fell over", "almost tipped"):
            self.assertEqual(F.terms(typed), ["tip"], typed)
            self.assertEqual(F.find(typed)[0], "robot_tips", typed)

    def test_spinning_out_is_slipping_and_not_spinning_is_not_backwards(self):
        self.assertEqual(F.terms("wheels spin out"), ["wheel", "wheelspin"])
        self.assertEqual(F.find("wheels spin out")[0], "wheel_slip")
        self.assertEqual(F.terms("wheels dont spin"), ["wheel", "nospin"])
        self.assertEqual(F.find("wheels dont spin")[:2], ["nothing_moves", "motor_dead"])
        self.assertNotIn("wheel_backwards", F.find("wheels dont spin")[:2])

    def test_moving_on_its_own_and_nobody_driving_are_creeping(self):
        self.assertEqual(F.terms("moves on its own"), ["creep"])
        self.assertEqual(F.terms("nobody is driving"), ["letgo"])
        for typed in ("moves on its own", "robot drifts when nobody is driving", "keeps rolling after i let go"):
            self.assertEqual(F.find(typed)[0], "creeps_when_idle", typed)

    def test_not_showing_up_and_cant_find_are_a_device_that_is_not_there(self):
        self.assertEqual(F.terms("not showing up"), ["notfound"])
        self.assertEqual(F.terms("cant reach the roborio"), ["notfound", "roborio"])
        self.assertEqual(F.find("cant reach the roborio")[:2], ["no_comms", "can_errors"])

    def test_an_elevator_that_doesnt_reach_the_top_is_not_a_device_out_of_reach(self):
        self.assertEqual(F.terms("elevator doesnt reach the top"), ["elevator", "reach", "top"])
        self.assertEqual(F.find("elevator doesnt reach the top")[0], "mechanism_off")

    def test_lost_comms_is_the_connection_and_lost_power_is_the_battery(self):
        self.assertEqual(F.terms("we lost comms"), ["disconnect"])
        self.assertEqual(F.find("we lost comms")[0], "comms_drops")
        self.assertEqual(F.terms("robot lost power"), ["lost", "power"])
        self.assertEqual(F.find("robot lost power")[0], "cuts_out")

    def test_the_middle_of_a_match_is_when_it_died_not_what_went_wrong(self):
        self.assertEqual(F.terms("died in the middle of a match"), ["died", "midmatch"])
        self.assertEqual(F.find("died in the middle of a match")[0], "cuts_out")

    def test_a_wheel_or_module_that_wont_steer(self):
        self.assertEqual(F.terms("module wont turn"), ["modul", "wontsteer"])
        for typed in ("module wont turn", "wheel wont steer", "wheel stuck pointing left"):
            self.assertEqual(F.find(typed)[0], "pod_not_moving", typed)

    def test_holding_still_and_holding_a_position(self):
        self.assertEqual(F.terms("arm wont hold still"), ["arm", "wobbl"])
        self.assertEqual(F.terms("wont hold still"), ["holdstill"])
        self.assertEqual(F.find("arm wont hold still")[0], "mechanism_shaky")
        self.assertEqual(F.find("wont hold still")[0], "creeps_when_idle")
        self.assertEqual(F.terms("elevator wont hold position"), ["elevator", "hold"])
        self.assertEqual(F.find("elevator wont hold position")[0], "mechanism_sags")

    def test_the_rest(self):
        self.assertEqual(F.terms("push code"), ["deploy"])
        self.assertEqual(F.find("push code")[0], "wont_deploy")
        self.assertEqual(F.terms("stop and go driving"), ["choppy", "driv"])
        self.assertEqual(F.find("stop and go driving")[0], "jerky")
        self.assertEqual(F.terms("cant drive in a straight line"), ["straight"])
        self.assertEqual(F.find("cant drive in a straight line")[0], "wont_drive_straight")


class Weighed(unittest.TestCase):
    """Words that were added and taken back, because each cost another phrasing its place."""

    def first(self, typed, want):
        got = F.find(typed)
        self.assertTrue(got, typed)
        self.assertEqual(got[0], want, (typed, got))

    def test_the_phrasings_they_cost(self):
        self.first("wheels spin in place", "wheel_slip")             # "spin" for a wheel that runs backwards
        self.first("slow to turn the wheels", "pod_slow")            # "slowly" for wheels that drift out of line
        self.first("heading drifts over time", "gyro")               # "heading" for field-relative forward
        self.first("leans in turns", "robot_tips")                   # "turning" for a robot that won't drive straight
        self.first("top speed is low", "robot_slow")                 # "high low" for shots that vary

    def test_the_words_are_not_back(self):
        self.assertNotIn("wheel_backwards", F.WORDS)
        for sid, word in (("pod_drifts", "slowly"), ("field_relative_wrong", "heading"), ("wont_drive_straight", "turning"),
                          ("shots_vary", "low"), ("comms_drops", "lost"), ("robot_wrong_direction", "drives")):
            self.assertNotIn(word, F.WORDS[sid].split(), sid)

    def test_words_that_say_nothing_still_find_nothing(self):
        for typed in ("it just doesnt work", "the robot is not working", "what is going on"):
            self.assertEqual(F.find(typed), [], typed)


if __name__ == "__main__":
    unittest.main()
