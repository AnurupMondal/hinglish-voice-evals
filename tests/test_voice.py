import base64
import json
import math
import random
from array import array

import httpx

from hve.llm import ScriptedLLM, tool_use_block
from hve.scoring.checks import run_checks
from hve.sim.call import run_call
from hve.sim.scenario import load_personas, load_scenarios
from hve.stats import word_error_rate
from hve.voice.audio import RATE, Audio, from_wav, mix_noise, rms, to_wav
from hve.voice.channel import VoiceChannel
from hve.voice.frontend import is_hinglish, to_roman, to_speakable, unmapped_words
from hve.voice.providers import FakeSTT, FakeTTS, SarvamConfig, SarvamSTT, SarvamTTS


def test_frontend_writes_hindi_in_devanagari_and_keeps_english():
    out = to_speakable("Ji, kal shaam 5 baje Dr. Sharma ka slot free hai.")
    assert out == "जी, कल शाम 5 बजे Doctor शर्मा का slot free है."


def test_frontend_leaves_english_sentences_alone():
    line = "Is the 6:30 pm slot free on the 18th?"
    assert not is_hinglish(line)
    assert to_speakable(line) == line


def test_frontend_spaces_phone_numbers_in_the_groups_said():
    assert "9 8 4 5 0, 1 2 3 4 5" in to_speakable("Aapka number 98450 12345 hai na?")
    assert "9 8 4 5 0, 1 2 3 4 5" in to_speakable("Your number is 9845012345.")


def test_to_roman_undoes_the_frontend_for_listed_words():
    line = "Ji, kal shaam 5 baje Sharma ka slot free hai"
    assert to_roman(to_speakable(line)).lower() == line.lower()


def test_unmapped_words_lists_latin_words_left_in_hinglish():
    gaps = unmapped_words(["Ji, kal ka appointment confirm hai", "Is the slot free?"])
    assert gaps["appointment"] == 1 and "slot" not in gaps   # the English sentence is skipped


def test_wav_round_trip_and_noise_at_requested_snr():
    tone = array("h", (int(8000 * math.sin(2 * math.pi * 440 * i / RATE)) for i in range(RATE)))
    speech = Audio(tone)
    assert from_wav(to_wav(speech)).samples == tone
    noisy = mix_noise(speech, 10.0, random.Random(1))
    noise_only = array("h", (a - b for a, b in zip(noisy.samples, tone)))
    measured = 20 * math.log10(rms(tone) / rms(noise_only))
    assert abs(measured - 10.0) < 0.5
    assert mix_noise(speech, None, random.Random(1)).samples == tone   # clean line


def test_word_error_rate():
    assert word_error_rate("kal shaam 5 baje", "kal shaam 5 baje") == 0
    assert word_error_rate("kal shaam 5 baje", "call shaam 9 baje") == 0.5
    assert word_error_rate("", "") == 0


def test_fake_transcriber_gets_worse_as_the_line_gets_noisier():
    assert FakeSTT.error_rate(None) == 0
    assert FakeSTT.error_rate(30) == 0
    assert FakeSTT.error_rate(5) > FakeSTT.error_rate(15) > 0


async def test_voice_call_records_what_was_heard_and_scores_it(data_dir):
    scenarios = {s.id: s for s in load_scenarios(data_dir / "scenarios")}
    scenario, persona = scenarios["s01_simple_booking"], load_personas(data_dir / "personas")["polite_hinglish"]
    caller = ScriptedLLM([
        "Namaste, mujhe Dr. Sharma ka appointment chahiye kal shaam 6 baje.",
        "Rohit Verma, aur number 9845012345.",
        "Haan ji, sahi hai.",
        "Theek hai, dhanyavaad. <hangup>",
    ])
    agent = ScriptedLLM([
        [tool_use_block("a", "check_availability", {"doctor_id": "dr_sharma", "date": "2026-12-15"})],
        "Ji, kal shaam 6 baje ka slot free hai. Aapka naam aur number bata dijiye?",
        "Rohit Verma ji, number 98450 12345, Dr. Sharma, Tuesday 15 December, shaam 6 baje. Confirm kar doon?",
        [tool_use_block("b", "book_appointment", {"doctor_id": "dr_sharma", "date": "2026-12-15", "time": "18:00",
                                                  "patient_name": "Rohit Verma", "phone": "9845012345"})],
        "Aapka appointment book ho gaya hai.",
    ])
    channel = VoiceChannel(stt=FakeSTT(), agent_tts=FakeTTS(), caller_tts=FakeTTS(), default_snr_db=None)
    record = await run_call(call_id="v", scenario=scenario, persona=persona, agent_llm=agent,
                            caller_llm=caller, channel=channel)
    assert record["turns"][0]["voice"]["spoken"].startswith("नमस्ते")
    caller_turns = [t for t in record["turns"] if t["role"] == "caller"]
    assert all(t["heard"] == t["text"] for t in caller_turns)          # clean line, fake transcriber
    result = run_checks(record, scenario, persona.language)
    assert result["passed_all"], result["checks"]
    voice = result["metrics"]["voice"]
    assert voice["wer_mean"] == 0 and voice["digit_turns"] == voice["digit_turns_kept"] == 2


def _sarvam_mock(seen):
    wav = base64.b64encode(to_wav(Audio(array("h", [0, 100, -100] * 100)))).decode()

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path == "/text-to-speech":
            return httpx.Response(200, json={"request_id": "r1", "audios": [wav]})
        return httpx.Response(200, json={"request_id": "r2", "transcript": "kal shaam 6 baje"})

    return httpx.AsyncClient(transport=httpx.MockTransport(handler), headers={"api-subscription-key": "k"})


async def test_sarvam_requests_match_the_documented_api():
    seen: list[httpx.Request] = []
    cfg = SarvamConfig(api_key="k")
    client = _sarvam_mock(seen)
    audio, _ = await SarvamTTS(cfg, "ishita", client).synthesize("कल शाम 6 बजे", "hi-IN")
    text, _ = await SarvamSTT(cfg, client).transcribe(audio)
    tts_req, stt_req = seen
    body = json.loads(tts_req.content)
    assert tts_req.headers["api-subscription-key"] == "k"
    assert body["language_code"] == "hi-IN" and body["speaker"] == "ishita" and body["model"] == "bulbul:v3"
    assert body["speech_sample_rate"] == RATE and body["output_audio_codec"] == "wav"
    assert len(audio.samples) == 300
    assert b'name="model"' in stt_req.content and b"saaras:v4" in stt_req.content
    assert b'name="mode"' in stt_req.content and b"translit" in stt_req.content
    assert text == "kal shaam 6 baje"


def test_numbers_said_as_words_are_not_transcription_errors():
    # Pairs from a real voice run: the caller wrote digits, the transcriber wrote Hindi words.
    from hve.voice.normalize import digits, normalize

    said, heard = "Ji, 9845012345.", "Ji nau aath chaar paanch shoonya ek do teen chaar paanch."
    assert word_error_rate(normalize(said), normalize(heard)) == 0
    assert digits(said) == digits(heard) == "9845012345"
    said = "Haan, Dr. Sharma ke saath kal shaam 6 baje appointment chahiye, jaldi."
    heard = "Haan, Doctor Sharma ke saath kal shaam chhah baje appointment chahiye jaldi."
    assert word_error_rate(normalize(said), normalize(heard)) == 0
    assert word_error_rate(normalize("Nahi ji, bas"), normalize("Nahi jee, bas")) == 0


def test_a_wrong_digit_still_counts():
    from hve.voice.normalize import digits, normalize

    said, heard = "9845012345", "nau aath chaar paanch shoonya ek do teen chaar saat"
    assert word_error_rate(normalize(said), normalize(heard)) == 0.1
    assert digits(said) not in digits(heard)


def test_names_do_not_make_an_english_sentence_hindi():
    # From a real run: "the" became "थे" and the transcriber heard "three day after tomorrow".
    from hve.voice.frontend import to_speakable

    s = "Hi Priya, I'd like to book an appointment with Dr. Sharma for the day after tomorrow at 5 pm, please."
    assert to_speakable(s) == s.replace("Dr. ", "Doctor ")
    assert "शर्मा" in to_speakable("Ji, Dr. Sharma ka slot free hai.")


def test_other_spellings_of_digits():
    from hve.voice.normalize import digits

    assert digits("Nav saat chaar ek shunya paanch paanch paanch chha chha.") == "9741055566"


def test_english_number_words_and_ordinals():
    from hve.voice.normalize import digits, normalize

    said, heard = "5:30 pm on the 16th works", "Five thirty P M on the sixteenth works"
    assert digits(said) == digits(heard)
    assert word_error_rate(normalize(said), normalize(heard)) == 2 / 9  # only "pm" heard as "p m"
    assert digits("26 ko main bahar hoon") == digits("chabbis ko main bahar hoon")
