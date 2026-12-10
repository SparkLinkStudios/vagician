


// I absolutely HATE C++
// I shamelessly admit that this main.cpp is written entirely by Claude. Good, C++ can go fuck itself and does not deserve my attention.


#include "teleport_chain/generate.hpp"
#include "game/source_math.hpp"
#include <iomanip>
#include <cstdlib>
#include <iostream>
#include <limits>
#include <string_view>

void PrintUsage(const char* prog_name)
{
    std::cerr << "Usage: " << prog_name
              << " <player_x> <player_y> <player_z>"
              << " <blue_x> <blue_y> <blue_z> <blue_pitch> <blue_yaw> <blue_roll>"
              << " <orange_x> <orange_y> <orange_z> <orange_pitch> <orange_yaw> <orange_roll>"
              << " [options]\n\n"
              << "Options:\n"
              << "  --crouched         Player is crouched (default: standing)\n"
              << "  --no-project       Do not project player to the first portal plane\n"
              << "  --gv <5135|9862>   Game version (default: 5135)\n"
              << "  --orange-last      Orange portal was placed/updated last (default: blue last)\n";
}

int main(int argc, char* argv[])
{
    // Initialize Source engine FPU state before running any math
    mon::MonocleFloatingPointScope fp_scope;

    if (argc < 16) {
        PrintUsage(argv[0]);
        return -1;
    }

    auto parse_float = [](const char* str) -> float {
        return std::strtof(str, nullptr);
    };

    // 1. Parse required positional arguments
    mon::Vector player_origin{
        parse_float(argv[1]),
        parse_float(argv[2]),
        parse_float(argv[3])
    };

    mon::Vector blue_pos{
        parse_float(argv[4]),
        parse_float(argv[5]),
        parse_float(argv[6])
    };
    mon::QAngle blue_ang{
        parse_float(argv[7]),
        parse_float(argv[8]),
        parse_float(argv[9])
    };

    mon::Vector orange_pos{
        parse_float(argv[10]),
        parse_float(argv[11]),
        parse_float(argv[12])
    };
    mon::QAngle orange_ang{
        parse_float(argv[13]),
        parse_float(argv[14]),
        parse_float(argv[15])
    };

    // 2. Parse optional flags
    bool crouched = false;
    bool project_to_plane = true;
    mon::GameVersion gv = mon::GameVersion::GV_5135;
    mon::PlacementOrder order = mon::PlacementOrder::_BLUE_UPTM;

    for (int i = 16; i < argc; ++i) {
        std::string_view arg = argv[i];
        if (arg == "--crouched") {
            crouched = true;
        } else if (arg == "--no-project") {
            project_to_plane = false;
        } else if (arg == "--orange-last") {
            order = mon::PlacementOrder::_ORANGE_UPTM;
        } else if (arg == "--gv" && i + 1 < argc) {
            std::string_view ver = argv[++i];
            if (ver == "5135") {
                gv = mon::GameVersion::GV_5135;
            } else if (ver == "9862" || ver == "9862575") {
                gv = mon::GameVersion::GV_9862575;
            } else {
                std::cerr << "Unknown game version: " << ver << "\n";
                return -1;
            }
        } else {
            std::cerr << "Unknown option: " << arg << "\n";
            PrintUsage(argv[0]);
            return -1;
        }
    }

    // 3. Construct entities and portal pair
    mon::Entity player = mon::Entity::CreatePlayerFromOrigin(player_origin, crouched);
    mon::PortalPair portals{blue_pos, blue_ang, orange_pos, orange_ang, order, gv};

    // 4. Configure and run the teleport chain simulation
    mon::TeleportChainParams params{&portals, player};
    params.project_to_first_portal_plane = project_to_plane;
    params.record_flags = mon::TCRF_NONE; // Disable debug recording for maximum speed

    mon::TeleportChainResult result;
    mon::GenerateTeleportChain(params, result);

    // 5. Check if VAG occurred (cum_teleports == -1)
    bool vag_occurred = (!result.max_tps_exceeded && result.cum_teleports == -1);

        // 5. Print the cumulative teleport count (-1 for a VAG, +1 for a normal teleport)
    std::cout << result.cum_teleports << '\n';
    std::cout << std::setprecision(std::numeric_limits<float>::max_digits10);
    std::cout << result.ent.player.origin.x << '\n';
    std::cout << result.ent.player.origin.y << '\n';
    std::cout << result.ent.player.origin.z << '\n';
    return 0;
}