import subprocess
import sys
import time
from datetime import datetime

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

python = sys.executable


def run_step(title, module, args=None):
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)

    cmd = [python, "-m", module]
    if args:
        cmd.extend(args)
    result = subprocess.run(cmd)

    if result.returncode != 0:
        print(f"\n❌ {title} Failed!")
        sys.exit(1)

    print(f"✅ {title} Completed!")


def main():
    print("🚀 Starting NewsScraper Pipeline (Refreshing every 15 minutes)...")
    cycle = 1
    while True:
        print(f"\n🔄 Starting Refresh Cycle #{cycle} at {time.strftime('%Y-%m-%d %H:%M:%S')}")

        now = datetime.now()
        timestamp_str = f"{now.day}-{now.month}-{str(now.year)[2:]}_{now.strftime('%H-%M')}"

        run_step(
            "STEP 1 : Fetch News and Create Raw JSON",
            "processors.raw_processor",
            [timestamp_str]
        )

        run_step(
            "STEP 2 : AI Processing using Gemini + TV9 Persona",
            "processors.ai_processor",
            [timestamp_str]
        )

        print("\n" + "=" * 60)
        print(f"🎉 Pipeline Cycle #{cycle} Completed Successfully!")
        print("=" * 60)

        cycle += 1
        print("🕒 Sleeping for 15 minutes before next refresh. Press Ctrl+C to stop...")
        try:
            time.sleep(15 * 60)
        except KeyboardInterrupt:
            print("\n🛑 Pipeline stopped by user.")
            break


if __name__ == "__main__":
    main()