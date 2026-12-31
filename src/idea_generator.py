from __future__ import annotations

import json
import re
from dataclasses import dataclass

from google import genai
from google.genai import types

from src.config import Settings


@dataclass
class SongConcept:
    title: str
    hook_line: str
    mood: str
    genre_tags: str
    bpm: int
    description: str
    tags: list[str]
    lyrics: str
    lyria_prompt: str
    cover_prompt: str


# Authentic original Hindi Lofi / Late-Night Chill fallback seeds used for --dry-run
# or when GEMINI_API_KEY is missing. Inspired by late-night Indian chill vibes (100% original).
FALLBACK_CONCEPTS: list[SongConcept] = [
    SongConcept(
        title="Khoya Tha Main | Late Night Hindi Lofi Song • Rain & Overthinking Vibes (Original)",
        hook_line="Baarish ki boondon mein tera naam tha",
        mood="Melancholic Rainy Night",
        genre_tags="hindi lofi, chill, romantic, slowed reverb aesthetic, acoustic guitar, soft rain",
        bpm=74,
        description=(
            "Khoya Tha Main is an original Hindi lofi track made for rainy evenings, late-night coding, "
            "and quiet overthinking sessions. Put on your headphones and unwind.\n\n"
            "Mood: Rainy Night • Chill • Romantic Lofi\n"
            "Produced with AI-assisted original music & visuals.\n\n"
            "#HindiLofi #LateNightVibes #ChillHindi #OriginalSong #LofiIndia"
        ),
        tags=["hindi lofi", "late night lofi", "rainy lofi hindi", "chill hindi songs", "original hindi song", "study music india"],
        lyrics=(
            "[Verse 1]\nKhidki pe boondein girti rahi\nTeri yaadein raat bhar chalti rahi\n"
            "Chai thandi ho gayi haathon mein\nKhamoshi boli teri baaton mein\n\n"
            "[Chorus]\nKhoya tha main tere khwabon mein\nBheeg gaya main un yaadon mein\n"
            "Chaand bhi ab so gaya hai\nDil mera bas tera ho gaya hai"
        ),
        lyria_prompt=(
            "Hindi lofi romantic chill ballad, warm male soft vocal, 74 BPM, vinyl crackle, "
            "gentle rain ambience, mellow Rhodes electric piano, fingerpicked acoustic guitar, deep soft sub bass, dusty boom-bap lofi drums"
        ),
        cover_prompt=(
            "aesthetic anime-inspired realistic illustration of a cozy Indian apartment balcony at rainy midnight, "
            "steaming cup of chai on wooden ledge, soft warm yellow lamp, distant blurred Mumbai city bokeh lights through rain droplets on glass, "
            "moody indigo and amber color grading, cinematic 16:9 composition, no text, no watermark"
        ),
    ),
    SongConcept(
        title="Chandni Raat Aur Chai | Cozy Hindi Lofi • Study & Sleep Vibes (Original)",
        hook_line="Taaron ke neeche teri baatein yaad aayein",
        mood="Cozy Midnight Nostalgia",
        genre_tags="hindi lofi, ambient piano, soft vocals, midnight chill, study beats",
        bpm=78,
        description=(
            "Chandni Raat Aur Chai blends warm Hindi lyrics with mellow keys and soft night ambience. "
            "Ideal for studying, reading, or drifting off to sleep.\n\n"
            "Mood: Cozy • Peaceful • Nostalgic\n"
            "Produced with AI-assisted original music & visuals.\n\n"
            "#HindiLofi #StudyBeats #MidnightChill #ChaiAndMusic #LofiHindi"
        ),
        tags=["chandni raat", "hindi lofi study", "cozy hindi music", "sleep lofi hindi", "indian lofi beats"],
        lyrics=(
            "[Verse 1]\nChhat pe hawaayein dheere se aayein\nPurane geet dil mein phir gungunaayein\n"
            "Thodi si shaanti thodi si thakan\nChandni mein dooba yeh sara chaman\n\n"
            "[Chorus]\nChandni raat aur garam si chai\nDheere se dil mein teri yaad aayi\n"
            "Waqt yeh ruk jaaye yahin kahin\nAaj ki raat bas sukoon hai yahin"
        ),
        lyria_prompt=(
            "Cozy Hindi lofi acoustic chill, dreamy soft female vocal, 78 BPM, soft felt piano chords, "
            "gentle bansuri flute whispers, soft brushed snare, warm tape saturation, starry terrace ambience"
        ),
        cover_prompt=(
            "cinematic digital painting of a peaceful Indian rooftop terrace under a glowing crescent moon, "
            "fairy lights softly strung overhead, a steaming clay kulhad chai cup on a low table beside an open notebook and headphones, "
            "deep teal night sky and warm amber glow, ultra aesthetic lofi art, 16:9, no text"
        ),
    ),
    SongConcept(
        title="Adhoori Baatein | Soft Romantic Hindi Lofi • Heartbreak & Night Drive (Original)",
        hook_line="Kuch baatein kehne se pehle hi kho gayi",
        mood="Bittersweet Romance",
        genre_tags="sad hindi lofi, romantic chill, night drive, reverb vocals, soft guitar",
        bpm=72,
        description=(
            "Adhoori Baatein is a soulful, late-night original Hindi lofi ballad for highway drives "
            "and quiet moments when memories feel closer.\n\n"
            "Mood: Bittersweet • Romantic • Night Drive\n"
            "Produced with AI-assisted original music & visuals.\n\n"
            "#SadHindiLofi #NightDriveIndia #RomanticLofi #HindiOriginal #ChillVibes"
        ),
        tags=["sad hindi lofi", "night drive hindi", "romantic lofi song", "heartbreak hindi lofi", "original lofi india"],
        lyrics=(
            "[Verse 1]\nSadak pe lights piche chhoot rahi thi\nDil ki khamoshi kuch keh rahi thi\n"
            "Phone pe likha tha jo bheja nahi\nDard tha gehra par dekha nahi\n\n"
            "[Chorus]\nAdhoori baatein aur raat ka safar\nHar mod pe bas tera hi asar\n"
            "Laut na aaye jo lamhe chale gaye\nDil mein woh dheere se bas reh gaye"
        ),
        lyria_prompt=(
            "Bittersweet Hindi lofi night drive track, breathy intimate male vocal, 72 BPM, reverb-soaked electric guitar arpeggio, "
            "warm analog synth pad, deep smooth bass, subtle ticking percussion, cinematic rainy car vibe"
        ),
        cover_prompt=(
            "moody cinematic scene from inside a car during a late-night rainy drive on an Indian expressway, "
            "raindrops streaking the windshield, glowing amber and red bokeh tail lights reflecting on wet asphalt, "
            "soft cyan dashboard glow, nostalgic lofi aesthetic, 16:9 widescreen, no text"
        ),
    ),
    SongConcept(
        title="Monsoon Ki Khushboo | Peaceful Hindi Acoustic Lofi • Relaxing Rain (Original)",
        hook_line="Pehli baarish aur mitti ki khushboo",
        mood="Fresh Monsoon Calm",
        genre_tags="monsoon lofi, hindi acoustic, peaceful chill, nature sounds, warm guitar",
        bpm=80,
        description=(
            "Monsoon Ki Khushboo brings the calm of first monsoon showers blended with soft Hindi "
            "melodies and warm acoustic chords.\n\n"
            "Mood: Monsoon • Calm • Refreshing\n"
            "Produced with AI-assisted original music & visuals.\n\n"
            "#MonsoonLofi #HindiAcoustic #RainyDayMusic #PeacefulHindi #IndianLofi"
        ),
        tags=["monsoon hindi lofi", "rain music india", "acoustic hindi chill", "relaxing lofi", "original hindi lofi"],
        lyrics=(
            "[Verse 1]\nBaadal jo aaye aasmaan pe chaaye\nThandi hawaayein naye rang laaye\n"
            "Gali ke mod pe bachpan muskuraye\nMitti ki khushboo dil ko chhoo jaaye\n\n"
            "[Chorus]\nMonsoon ki khushboo aur tera saath\nBheeg jaayein hum is shaam ke haath\n"
            "Halki si dhun pe naache yeh mann\nKhil utha phir se sara aangan"
        ),
        lyria_prompt=(
            "Warm Hindi monsoon lofi acoustic song, soothing soft duet vocal vibe, 80 BPM, crisp acoustic guitar strumming, "
            "delicate tabla-inspired soft lofi beat, gentle rain and distant thunder texture, cozy nostalgic harmony"
        ),
        cover_prompt=(
            "warm aesthetic illustration of a quiet colonial-era Indian street cafe window during monsoon rain, "
            "lush green potted plants glistening outside, soft glowing pendant lights reflecting on wet cobblestones, "
            "sage green and warm golden palette, peaceful lofi mood, 16:9, no text"
        ),
    ),
    SongConcept(
        title="Tere Bina Sukoon Nahi | Dreamy Hindi Lofi • Midnight Headphones Mix (Original)",
        hook_line="Neend se pehle bas tera khayal aata hai",
        mood="Dreamy Intimate Night",
        genre_tags="dreamy hindi lofi, soft romantic, ambient vocal, warm keys, sleep chill",
        bpm=70,
        description=(
            "Tere Bina Sukoon Nahi is a gentle, dreamy Hindi lofi track crafted for quiet midnight "
            "listening with headphones on.\n\n"
            "Mood: Dreamy • Romantic • Sleep Chill\n"
            "Produced with AI-assisted original music & visuals.\n\n"
            "#DreamyLofi #HindiRomanticLofi #SleepMusicIndia #OriginalSong #MidnightVibes"
        ),
        tags=["dreamy hindi lofi", "romantic hindi chill", "midnight headphones", "slow lofi hindi", "indian chill music"],
        lyrics=(
            "[Verse 1]\nKamre mein halki si roshni jale\nWaqt ke kaante ab dheere se chalein\n"
            "Aankhon mein sapne tere sajne lage\nKhamosh raatein bhi kehne lage\n\n"
            "[Chorus]\nTere bina ab sukoon nahi milta\nKisi aur se yeh dil nahi milta\n"
            "Har saans mein bas tera hi naam\nTu hi subah meri tu hi meri shaam"
        ),
        lyria_prompt=(
            "Dreamy slow Hindi lofi ballad, soft airy female vocal, 70 BPM, warm ambient synth pads, "
            "gentle harp-like plucked melody, very soft vinyl noise, minimalist heartbeat kick, emotional late-night intimacy"
        ),
        cover_prompt=(
            "serene aesthetic illustration of a cozy bedroom desk at midnight with glowing warm desk lamp, "
            "soft curtains moving gently by an open window revealing a starry purple-blue sky and distant sleepy city lights, "
            "headphones resting beside a journal, dreamy lofi atmosphere, 16:9, no text"
        ),
    ),
]


def _extract_json_array(raw_text: str) -> list[dict]:
    text = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if fence_match:
        text = fence_match.group(1).strip()
    parsed = json.loads(text)
    if isinstance(parsed, dict) and "songs" in parsed:
        return list(parsed["songs"])
    if isinstance(parsed, list):
        return parsed
    raise ValueError("Gemini output was not a JSON array of songs")


def generate_song_concepts(
    settings: Settings,
    count: int,
    recent_titles: list[str],
    force_fallback: bool = False,
) -> list[SongConcept]:
    """Generate `count` unique Hindi Lofi concepts via Gemini Free Tier (with offline fallback)."""
    if force_fallback or not settings.gemini_api_key:
        concepts: list[SongConcept] = []
        for idx in range(count):
            base = FALLBACK_CONCEPTS[idx % len(FALLBACK_CONCEPTS)]
            concepts.append(base)
        return concepts

    avoid_block = "\n".join(f"- {t}" for t in recent_titles[:30]) or "- (none yet)"
    system_prompt = (
        f"You are the creative director for '{settings.channel_name}', a fast-growing Indian YouTube music channel "
        f"specializing in {settings.channel_niche} (inspired by the mood and packaging of top Indian lofi channels "
        "like SR Lofi and late-night Hindi study/chill playlists, but 100% ORIGINAL songs with zero Bollywood remixes "
        "and zero real singer impersonations).\n\n"
        "Return ONLY a valid JSON array of exactly "
        f"{count} original song objects with these exact keys:\n"
        "- title: YouTube-ready Hindi/Hinglish title formatted like '<Hinglish Song Name> | <Mood/Use-Case> Hindi Lofi • <Vibe> (Original)' (max 95 chars)\n"
        "- hook_line: One short emotional Hinglish line (max 60 chars)\n"
        "- mood: 2-4 words\n"
        "- genre_tags: comma-separated musical style tags (English, for ACE-Step prompt)\n"
        "- bpm: integer between 68 and 92\n"
        "- description: SEO-friendly 4-6 line YouTube description mentioning late-night chill/study/rain vibes, disclosure that music & visuals are AI-assisted originals, and 5 hashtags\n"
        "- tags: array of 8-12 concise lowercase search tags\n"
        "- lyrics: clean original Hinglish lyrics using [Verse 1], [Chorus], [Verse 2], [Outro] tags (12-20 lines total, conversational poetic Hindi written in Roman script)\n"
        "- lyria_prompt: rich English music generation prompt specifying Hindi lofi vocals (soft male or female, NEVER naming real singers), BPM, instruments (acoustic guitar, Rhodes, soft bansuri/tabla textures, vinyl crackle, rain), and warm lofi mix\n"
        "- cover_prompt: cinematic 16:9 Indian aesthetic lofi artwork prompt (no text, no logos, no watermark, cozy lighting, rainy window / rooftop chai / night drive / monsoon street / bedroom lamp)\n\n"
        f"Avoid repeating or closely resembling these recent titles:\n{avoid_block}\n"
        "Ensure all "
        f"{count} songs span distinct moods, vocal styles (mix soft male, airy female, and occasional cozy acoustic duet textures), "
        "and relatable Indian visual settings (Mumbai rain balcony, Delhi winter terrace chai, highway night drive, quiet hostel study desk, monsoon café window, sleeper train window). "
        "Start every song's lyrics with a strong emotional 2-line hook so the track grabs listeners in the first 10 seconds. "
        "Keep Hindi lyrics poetic, natural, singable, and free of awkward literal translations."
    )

    client = genai.Client(api_key=settings.gemini_api_key)
    response = client.models.generate_content(
        model=settings.gemini_text_model,
        contents=system_prompt,
        config=types.GenerateContentConfig(
            temperature=0.9,
            response_mime_type="application/json",
        ),
    )

    items = _extract_json_array(response.text or "")
    concepts: list[SongConcept] = []
    for raw in items[:count]:
        concepts.append(
            SongConcept(
                title=str(raw["title"]).strip()[:100],
                hook_line=str(raw.get("hook_line", "")).strip(),
                mood=str(raw.get("mood", "Late Night Chill")).strip(),
                genre_tags=str(raw.get("genre_tags", "hindi lofi, chill, romantic")).strip(),
                bpm=int(raw.get("bpm", 76)),
                description=str(raw.get("description", "")).strip(),
                tags=[str(t).strip() for t in (raw.get("tags") or [])][:15],
                lyrics=str(raw["lyrics"]).strip(),
                lyria_prompt=str(raw["lyria_prompt"]).strip(),
                cover_prompt=str(raw["cover_prompt"]).strip(),
            )
        )

    if len(concepts) < count:
        raise RuntimeError(f"Expected {count} concepts from Gemini, got {len(concepts)}")
    return concepts
