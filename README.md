# VAGician
A tool for finding the required viewsnap angle to trigger VAG in Portal 1 engine

VAGician finds the exact viewsnap angle that will trigger a Vertical Angle Glitch in Portal 1

You will also need the compiled version of UncraftedName's Monocle, present as vag_checker.exe.
To compile it yourself, download from https://github.com/UncraftedName/Monocle, and put the main.cpp present in this repo into the src folder of monocle_lib. It's a 32 bit wrapper and needs to be called via subprocess.

**Initial conditions**

`player_startpos` is your starting position (something repeatable, like pressed against a wall or having done a QCE)

`entry_portal_pos` is the position of whatever portal you're entering (triggering VAG on)

`entry_portal_yaw` is the yaw angle of your entry portal

`portal_2_pos` is the position of your other portal

`portal_2_rot` is the rotation angles of your other portal

**Search settings**

`last_portal` sets which portal you shot last (0 is the entry portal, 1 is the exit portal)

`check_standing` is whether to check for standing VAGs

`check_crouched` is whether to check for crouched VAGs

`max_search_ticks` is the maximum number of ticks to search. increase this if you're getting "0 candidate ranges"

`start_search_tick` is the tick to start on for the search. increase this to reduce processing time when you start far from the portal.

`coarse_angle_step` is increment angle for the coarse search while looking for sign changes. increasing this can find more VAG options but will take longer.

`ulps` is the maximum number of ULPs to check behind the portal plane. increasing this can find more VAGs but will increase processing time.

`signed_ulps` is whether to check for positions in front of the portal plane

`max_crouched_ticks` is how many ticks to search while crouched. crouched speed is 1/3 the normal speed, so this should be around 3x max_search_ticks
