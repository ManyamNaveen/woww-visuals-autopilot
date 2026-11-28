
import os
import time

from dotenv import load_dotenv
from google import genai

load_dotenv()

API_KEY = os.getenv("AI_API_KEY")
MODEL = "gemini-3.5-flash-lite"

PROMPT = """
You are the creative director of WOWW VISUALS.

Niche: Surreal, impossible visual experiences.
Style: Cinematic, photorealistic, mysterious, high contrast.

Generate 3 completely original YouTube Shorts concepts.

For each concept provide:
1. Catchy title.
2. First 3-second visual hook.
3. Visual storyline.
4. Five distinct cinematic scenes.
5. Camera movements.
6. Sound design.
7. Surprising final reveal.

Requirements:
- 25-second vertical video.
- Understandable without dialogue.
- Achievable using AI images and FFmpeg animation.
- No copyrighted characters or generic ideas.
- Make all three concepts visually different.

Make the concepts spectacular enough to stop someone scrolling.
"""

def main():
    if not API_KEY:
        raise SystemExit("ERROR: AI_API_KEY missing from .env")

    client = genai.Client(api_key=API_KEY)

    delays = [5, 15, 30]

    for attempt in range(4):
        try:
            print(f"Connecting to Gemini... Attempt {attempt + 1}/4")

            response = client.models.generate_content(
                model=MODEL,
                contents=PROMPT,
            )

            if not response.text:
                print("Gemini returned an empty response.")
                return

            print("\n========== WOWW VISUALS CONCEPTS ==========\n")
            print(response.text)
            print("\n========== GENERATION SUCCESSFUL ==========")
            return

        except Exception as error:
            message = str(error)
            is_overloaded = "503" in message

            if is_overloaded and attempt < 3:
                delay = delays[attempt]
                print(f"Gemini is overloaded. Retrying in {delay} seconds...")
                time.sleep(delay)
                continue

            print(f"\nGemini request failed: {type(error).__name__}")
            print(message)
            return


if __name__ == "__main__":
    main()
