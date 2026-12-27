"""Command line: python -m atn mission | impersonation | fake_reviews | bad_work | all | serve"""

import argparse
import sys

from dotenv import load_dotenv

from .attacks import ATTACKS, Report
from .city import arrival_times
from .world import World


def show_mission() -> bool:
    world = World()
    mission = world.run_mission()
    for entry in world.network.log.entries:
        print(f"{entry['number']:>3}  {entry['actor']:<14} {entry['text']}")
        if entry["why"]:
            print(f"     {'':<14} {entry['why']}")
    requests = {request["id"]: request for request in mission["requests"]}
    print("\nThe plan")
    for route in mission["routes"]:
        places = [requests[stop]["place"] for stop in route["stops"]]
        stops = [f"{place} ({minutes:.0f} min)" for place, minutes in zip(places, arrival_times(places))]
        print(f"  {route['van']}: {', '.join(stops)}")
    print(f"\nMission {mission['status']}. {mission['note']}")
    print(f"Audit log intact: {'yes' if world.network.log.is_intact() else 'NO'}")
    return mission["status"] == "completed"


def show_attack(name: str) -> bool:
    report: Report = ATTACKS[name](World())
    print(f"\n{report.attack}: {report.goal}")
    for number, attempt in enumerate(report.attempts, start=1):
        print(f"  {number}. {attempt['tried']}\n     {attempt['response']}")
    print("  Reputation")
    for row in report.reputation:
        print(f"     {row['name']:<18} {row['before']:>5} to {row['after']}")
    print(f"  Mission: {report.mission}")
    print(f"  Result: {'the network survived' if report.survived else 'THE ATTACK GOT THROUGH'}")
    print(f"  To be honest: {report.honest_note}")
    return report.survived


def main() -> int:
    parser = argparse.ArgumentParser(prog="atn", description="Agent Trust Network")
    parser.add_argument("command", choices=["mission", *ATTACKS, "all", "serve"])
    parser.add_argument("--port", type=int, default=8000, help="port for serve")
    options = parser.parse_args()
    load_dotenv()  # optional LLM settings, see .env.example

    if options.command == "serve":
        import uvicorn

        print(f"Open http://localhost:{options.port}")
        uvicorn.run("atn.server:app", host="127.0.0.1", port=options.port, log_level="warning")
        return 0
    if options.command == "mission":
        return 0 if show_mission() else 1
    if options.command == "all":
        results = [show_mission(), *[show_attack(name) for name in ATTACKS]]
        return 0 if all(results) else 1
    return 0 if show_attack(options.command) else 1


if __name__ == "__main__":
    sys.exit(main())
