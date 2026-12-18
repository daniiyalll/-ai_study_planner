"""Optional OpenAI-compatible LLM + honest local study-coach fallback.

Set LLM_API_KEY (and optionally LLM_BASE_URL / LLM_MODEL) to enable the
LLM. Defaults target Groq's free tier (llama-3.3-70b-versatile); any
OpenAI-compatible provider works -- see .env.example. Without a key,
answers come from a small rule-based study coach and are labelled as
such -- it never pretends to be an LLM.
"""
import json
import os
import urllib.error
import urllib.request


def llm_configured():
    return bool((os.environ.get("LLM_API_KEY") or "").strip())


def ask_llm(question, context=""):
    """Call an OpenAI-compatible /chat/completions endpoint. Raises on error."""
    base = (os.environ.get("LLM_BASE_URL") or "https://api.groq.com/openai/v1").strip().rstrip("/")
    model = (os.environ.get("LLM_MODEL") or "llama-3.3-70b-versatile").strip()
    system = ("You are a helpful study assistant for a university student. "
              "Explain clearly, use examples, and keep answers focused.")
    if context:
        system += ("\nAnswer using ONLY the following excerpts from the student's "
                   "notes, and cite them like [document, p. N]. If the excerpts do "
                   "not answer the question, say so.\n\n" + context)
    payload = json.dumps({
        "model": model,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": question}],
        "temperature": 0.4,
    }).encode("utf-8")
    request = urllib.request.Request(
        base + "/chat/completions", data=payload, method="POST",
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {os.environ['LLM_API_KEY'].strip()}"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        data = json.loads(response.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"].strip()


_COACH_TOPICS = [
    (("plan", "schedule", "timetable", "organise", "organize"),
     "Build your plan around deadlines: list each subject with its exam/assignment "
     "date and your current preparation %, give the hardest, least-prepared, "
     "soonest-due subjects the first blocks of the day, and work in 60-90 minute "
     "sessions with 15-minute breaks. That's exactly what the Schedule page here "
     "generates from your availability -- add your subjects and free slots, then "
     "click 'Generate schedule'."),
    (("exam", "test", "revision", "revise", "prepare"),
     "For exam revision, work backwards from the date: first pass cover the whole "
     "syllabus with active recall (close the notes and write what you remember), "
     "second pass do past-paper questions under time, final days only fix weak "
     "topics. Short daily sessions beat one long cram -- mark sessions Completed "
     "here so your preparation % and re-planning stay honest."),
    (("focus", "concentrate", "distract", "procrastinat", "pomodoro"),
     "Try 50 minutes of single-task study with your phone in another room, then a "
     "10-minute break away from the screen. Before each block, write the one "
     "outcome you want ('finish 10 practice questions on normalization'). If you "
     "miss a block, mark it Missed here and the planner will re-slot it instead "
     "of letting it pile up."),
    (("memor", "remember", "forget", "flashcard"),
     "Memory sticks with retrieval practice and spacing: quiz yourself instead of "
     "re-reading, and revisit each topic after 1 day, 3 days, then a week. "
     "Upload your lecture PDF on this page and ask questions against it -- "
     "answering from your own notes is a strong form of active recall."),
    (("motivat", "stress", "overwhelm", "tired", "give up"),
     "Feeling behind is normal with a full course load. Shrink the next step until "
     "it's trivial ('open the notes, do one example'), finish one short session, "
     "and let the progress chart show the momentum. If stress is affecting your "
     "health or sleep, please talk to your university's student support service."),
]


def local_coach_answer(question):
    q = (question or "").lower()
    for keywords, answer in _COACH_TOPICS:
        if any(k in q for k in keywords):
            return answer
    return (
        f"Here's a study-coach way to approach \"{question.strip()}\":\n"
        "1. Break it into the smallest sub-questions you can answer from your notes.\n"
        "2. Upload the relevant lecture PDF above and ask in PDF mode -- I'll answer "
        "from your own material with citations.\n"
        "3. Write a 3-5 line summary in your own words, then test yourself on it tomorrow.\n\n"
        "(This is the built-in local study coach, not a full LLM. Add an LLM_API_KEY "
        "in .env for general-knowledge answers, or use PDF mode for answers grounded "
        "in your notes.)"
    )
