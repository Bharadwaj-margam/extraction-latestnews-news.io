import subprocess
import sys
import time

python = sys.executable


def run_step(title, module):
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)

    result = subprocess.run([python, "-m", module])

    if result.returncode != 0:
        print(f"\n❌ {title} Failed!")
        sys.exit(1)

    print(f"✅ {title} Completed!")


def main():
    print("🚀 Starting NewsScraper Pipeline (Refreshing every 15 minutes)...")
    cycle = 1
    while True:
        print(f"\n🔄 Starting Refresh Cycle #{cycle} at {time.strftime('%Y-%m-%d %H:%M:%S')}")

        run_step(
            "STEP 1 : Fetch Latest News from NewsData.io",
            "collectors.newsdata_collector"
        )

        run_step(
            "STEP 2 : Create Raw News JSON",
            "processors.raw_processor"
        )

        run_step(
            "STEP 3 : AI Processing using Gemini + TV9 Persona",
            "processors.ai_processor"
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