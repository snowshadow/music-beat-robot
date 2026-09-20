import argparse
import json
import queue


def main():
    parser = argparse.ArgumentParser(description="Local microphone beat monitor")
    parser.add_argument("--file", help="Replay local audio in real time through the same causal detector")
    parser.add_argument("--device", type=int, help="Input device index")
    parser.add_argument("--list-devices", action="store_true")
    parser.add_argument("--record", action="store_true", help="Save microphone audio locally for validation")
    parser.add_argument("--duration", type=float, help="Stop after N seconds of audio")
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--avatar", action="store_true", help="Open local avatar stage (headless: print URL only)")
    parser.add_argument("--autostart", action="store_true")
    parser.add_argument("--log-dir", default="logs")
    parser.add_argument("--screenshot", help="Save window screenshot when finished")
    parser.add_argument("--quit-when-finished", action="store_true")
    args = parser.parse_args()
    if args.list_devices:
        import sounddevice as sd
        print(sd.query_devices())
        return 0
    if args.headless:
        from .engine import Session
        from .stage import Stage
        stage = Stage() if args.avatar else None
        if stage:
            print(json.dumps({'avatar_url': stage.start()}), flush=True)
        session = Session(device=args.device, file=args.file, record=args.record,
                          duration=args.duration, log_dir=args.log_dir,
                          event_sink=stage.publish if stage else None)
        session.start()
        try:
            while True:
                try:
                    event = session.events.get(timeout=.5)
                except queue.Empty:
                    continue
                if event["type"] in ("loading", "state", "session", "summary", "error"):
                    print(json.dumps(event, ensure_ascii=False), flush=True)
                if event["type"] == "finished":
                    break
        except KeyboardInterrupt:
            session.stop()
        session.thread.join(timeout=5)
        if stage:
            stage.close()
        return 1 if session.error else 0
    from .ui import run_ui
    return run_ui(args)


if __name__ == "__main__":
    raise SystemExit(main())
