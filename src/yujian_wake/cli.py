"""Local-only playground; tick prints events but does not deliver them."""
import argparse
import json
from .core import WakeEngine, WakeError


def main():
    parser = argparse.ArgumentParser(description="Yujian Wake local demo")
    parser.add_argument("--state", default=".local/wake-state.json")
    command = parser.add_subparsers(dest="action", required=True)
    command.add_parser("status")
    command.add_parser("resume")
    command.add_parser("pause")
    command.add_parser("cancel")
    s = command.add_parser("schedule")
    schedule_time = s.add_mutually_exclusive_group(required=True)
    schedule_time.add_argument("--at", help="ISO 8601 with explicit timezone")
    schedule_time.add_argument("--in-seconds", type=int, help="Schedule relative to current time")
    s.add_argument("--tag", default="check_in")
    command.add_parser("tick")
    d = command.add_parser("delivery")
    d.add_argument("--wake-id", required=True)
    d.add_argument("--status-code", type=int, required=True)
    a = command.add_parser("decide")
    a.add_argument("--wake-id", required=True)
    a.add_argument("--decision", choices=("silent", "contact"), required=True)
    a.add_argument("--next-at", default="")
    a.add_argument("--tag", default="check_in")
    args = parser.parse_args()
    engine = WakeEngine(args.state)
    try:
        if args.action == "resume":
            engine.resume()
        elif args.action == "pause":
            engine.pause()
        elif args.action == "cancel":
            engine.cancel()
        elif args.action == "schedule":
            if args.in_seconds is not None:
                from .core import iso
                when = iso(engine.clock() + args.in_seconds)
            else:
                when = args.at
            engine.schedule(when, args.tag)
        elif args.action == "tick":
            print(json.dumps(engine.tick(), ensure_ascii=False))
            return
        elif args.action == "delivery":
            engine.delivery_result(args.wake_id, args.status_code)
        elif args.action == "decide":
            print(json.dumps(engine.decide(args.wake_id, args.decision,
                         next_at=args.next_at, tag=args.tag), ensure_ascii=False))
            return
        print(json.dumps(engine.status(), ensure_ascii=False))
    except WakeError as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
