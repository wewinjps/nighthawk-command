#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""영어 기본 고서 판본 생성기 — Project Gutenberg 퍼블릭 도메인 원문(0원).

2026-12-22 대표 지시
  "저작권없는 고서는 단권으로 있는 1권짜리만 작업하도록 한다. … 적어도 100장 넘는 거"
  "기본은 영어번역이고 그 외 국가에서 보면 자동으로 그 나라 맞게 나오게"

무엇을 하나
  ① Project Gutenberg 원문(pg2680.txt · pg205.txt)을 받아(이미 받았으면 캐시 사용)
     머리말·꼬리말을 걷어 내고, 12권 / 18장으로 **완본 그대로** 나눈다(축약 0건).
  ② 원문 전체 본문 + 이 판본에서 새로 쓴 편집 해설(장별 실전 노트·4주 읽기 계획·한눈에 보기·
     사실과 숫자·현대 사례 3건·실천 워크시트 30항목)을 합쳐 단일 언어(en) 원고를 만든다.
  ③ `data/classics-books/<slug>/content.py` · `manifest.json` 으로 저장한다.
     — 한 파일에는 한 언어만. 다른 언어 판본은 `_<lang>` 파일로 따로 만들며 섞지 않는다.

사용
    python3 scripts/classics_gutenberg_en.py --all
    python3 scripts/classics_gutenberg_en.py meditations-en
    python3 scripts/classics_gutenberg_en.py walden-en
"""
from __future__ import annotations

import argparse
import json
import os
import re
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC_DIR = os.path.join(ROOT, "data", "classics-src")
BOOKS = os.path.join(ROOT, "data", "classics-books")

SOURCES = {
    "meditations-en": {
        "gid": 2680,
        "url": "https://www.gutenberg.org/cache/epub/2680/pg2680.txt",
        "start": "*** START OF THE PROJECT GUTENBERG EBOOK MEDITATIONS ***",
        "end": "*** END OF THE PROJECT GUTENBERG EBOOK MEDITATIONS ***",
        "title": "Meditations", "author": "Marcus Aurelius",
    },
    "walden-en": {
        "gid": 205,
        "url": "https://www.gutenberg.org/cache/epub/205/pg205.txt",
        "start": "*** START OF THE PROJECT GUTENBERG EBOOK WALDEN, AND ON THE DUTY OF CIVIL DISOBEDIENCE ***",
        "end": "*** END OF THE PROJECT GUTENBERG EBOOK WALDEN, AND ON THE DUTY OF CIVIL DISOBEDIENCE ***",
        "title": "Walden", "author": "Henry David Thoreau",
    },
}


def fetch_source(slug: str) -> str:
    src = SOURCES[slug]
    os.makedirs(SRC_DIR, exist_ok=True)
    path = os.path.join(SRC_DIR, "pg%d.txt" % src["gid"])
    if not (os.path.isfile(path) and os.path.getsize(path) > 100000):
        req = urllib.request.Request(src["url"], headers={"User-Agent": "MoneyArchiveLab-Classics/1.0"})
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read()
        with open(path, "wb") as f:
            f.write(data)
    with open(path, encoding="utf-8", errors="replace") as f:
        raw = f.read()
    return raw.replace("\r\n", "\n").replace("\r", "\n")


def split_body(raw: str, slug: str) -> str:
    src = SOURCES[slug]
    a = raw.find(src["start"])
    b = raw.find(src["end"])
    if a < 0 or b < 0:
        raise RuntimeError("Gutenberg 경계 표식을 찾지 못함: " + slug)
    return raw[a + len(src["start"]):b]


def clean_para(s: str) -> str:
    s = " ".join(x.strip() for x in s.strip().split("\n")).strip()
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"_([^_]+)_", r"\1", s)          # Gutenberg italics markup
    s = s.replace("--", "—")
    s = s.replace("  ", " ")
    return s.strip()


def paras(text: str) -> list[str]:
    out = []
    for block in re.split(r"\n\s*\n+", text):
        s = clean_para(block)
        if not s:
            continue
        # 페이지 머리글·번호만 있는 줄은 건너뛴다
        if re.fullmatch(r"\[?\d{1,3}\]?", s):
            continue
        out.append(s)
    return out


# ════════════════════════════════════════════════════════════════════════════
# A. MEDITATIONS — 원문 12권 + 편집 해설
# ════════════════════════════════════════════════════════════════════════════
MEDITATIONS_META = {
    "TITLE": "Meditations",
    "SUB": "The Complete Unabridged Text · Twelve Books · The George Long Translation (1862) · English Edition",
    "AUTHOR": "Marcus Aurelius",
    "TRANS": "Translated by George Long",
    "PUB": "MoneyArchiveLab",
    "LANG": "en",
    "TRANSLATOR_NOTE_TITLE": "Introduction — by George Long (1862)",
    "HOW_TO_READ_TITLE": "A Note on This Edition and How to Read It",
    "HOW_TO_READ": [
        ["What this edition is",
         "This volume contains the complete text of all twelve books of the Meditations of Marcus Aurelius in "
         "George Long's English translation, first published in 1862 and now in the public domain. The text is "
         "reproduced from Project Gutenberg eBook #2680 without abridgement: every passage of Long's translation "
         "is here."],
        ["Read one book at a time",
         "The Meditations is a private notebook, not a treatise with an argument that must be followed from page "
         "one. Each book is a sequence of short entries written for the author alone. Read a book in a sitting, "
         "or a few entries a day, and return to the lines that press on you."],
        ["The editorial notes",
         "Every book is followed by a short practical note written for this edition and three prompts headed "
         "Try This Today. They are modern commentary, clearly set apart from Marcus's text, and they are meant "
         "to be used, not admired. The appendices add a four-week plan, a summary table, a fact sheet, three "
         "modern cases, and a thirty-item worksheet."],
        ["A note on the translation",
         "George Long's Victorian prose is formal and sometimes archaic. It has been kept as it stands rather "
         "than modernized, so that this edition remains a faithful record of a public-domain translation. Where "
         "a sentence is difficult, read it aloud; the rhythm usually carries the sense."],
    ],
    "HOW_TO_READ_NOTE": "All editorial material in this edition is originally written for MoneyArchiveLab. "
                        "The Latin and Greek terms that Long leaves untranslated are part of his text and are kept.",
    "CHRONO_TITLE": "A Timeline of Marcus Aurelius",
    "CHRONO": [
        ["A.D. 121", "Born in Rome on 26 April into a distinguished Roman family."],
        ["c. 133", "Noticed by the emperor Hadrian, who nicknamed him Verissimus ('most truthful')."],
        ["138", "Adopted by Antoninus Pius, who had been adopted by Hadrian as his successor."],
        ["145", "Marries Faustina the Younger, daughter of Antoninus Pius."],
        ["161", "Becomes emperor on 7 March, and rules jointly with his adoptive brother Lucius Verus."],
        ["162–166", "Parthian War; the eastern frontier is fought over during these years."],
        ["169", "Lucius Verus dies; Marcus rules alone."],
        ["166–180", "Marcomannic Wars on the Danube frontier; much of the Meditations is written in camp."],
        ["c. 170–180", "Writes the twelve books of the Meditations in Greek, for himself alone."],
        ["180", "Dies on 17 March, at Sirmium or Vindobona, aged 58. His son Commodus succeeds him."],
        ["1558", "First printed edition, published in Zurich by Wilhelm Xylander."],
        ["1634", "Meric Casaubon publishes the first English translation."],
        ["1862", "George Long's translation, The Thoughts of the Emperor Marcus Aurelius Antoninus, is published."],
        ["2026", "This complete English edition, with new editorial notes and reading guide."],
    ],
    "BIO_TITLE": "About Marcus Aurelius",
    "BIO": [
        "Marcus Aurelius Antoninus (A.D. 121–180) was Roman emperor from 161 until his death. He was the last of "
        "the rulers later called the Five Good Emperors, and the first emperor since Augustus to be praised as a "
        "philosopher in his own right. He was schooled in rhetoric and law, but the Stoic teaching he received "
        "as a young man stayed with him: that virtue is the only good, that our judgments rather than events make "
        "us miserable, and that the present moment is all we ever have to act in.",
        "The Meditations was never meant for publication. It is the private notebook of a man who was tired, "
        "often ill, and repeatedly called away to war. Its recurring instructions — examine your impression, "
        "do the work in front of you, stop arguing with what you cannot change, treat others as fellow citizens — "
        "are the same ones Stoic teachers had given for centuries. What makes the book endure is the voice: "
        "direct, unfinished, and plainly spoken to himself.",
    ],
    "COPYRIGHT": [
        ["Original title", "Τὰ εἰς ἑαυτόν (Ta eis heauton) · Meditations · c. A.D. 170–180"],
        ["Author", "Marcus Aurelius Antoninus (26 April A.D. 121 – 17 March A.D. 180)"],
        ["English text", "The Thoughts of the Emperor Marcus Aurelius Antoninus, translated by George Long (1862) · Project Gutenberg #2680"],
        ["Edition", "2026 English edition · complete unabridged text · MoneyArchiveLab"],
        ["Contents", "Twelve books · George Long's introduction · editorial notes · reading guide · appendices"],
        ["Rights", "The Greek original and Long's 1862 translation are in the public domain. Editorial notes, "
                   "appendices and cover of this edition belong to MoneyArchiveLab."],
    ],
    "COPYRIGHT_NOTE": [
        "This book is a single-language English edition. The classical text is the complete text of the twelve "
        "books as translated by George Long in 1862. It has not been shortened or rewritten. Editorial notes and "
        "appendices written for this edition are the only new material and are placed after each book or in the "
        "appendices, so that the original text can always be read on its own.",
        "Source text: Project Gutenberg eBook #2680, Meditations, by Marcus Aurelius, translated by George Long. "
        "Project Gutenberg is a registered trademark and this edition is not affiliated with the Project Gutenberg "
        "Literary Archive Foundation.",
    ],
    "SOURCES_TITLE": "Sources",
    "SOURCES": [
        "Project Gutenberg eBook #2680 · Meditations · Marcus Aurelius · translated by George Long (1862). https://www.gutenberg.org/ebooks/2680",
        "George Long, The Thoughts of the Emperor Marcus Aurelius Antoninus (London: Bell and Daldy, 1862).",
        "Editorial notes, reading guide and appendices written for MoneyArchiveLab, 2026.",
    ],
    "CLOSING_TITLE": "A Closing Note",
    "CLOSING": [
        "Marcus wrote these pages for nobody but himself, and expected them to be forgotten. They were not "
        "forgotten. The lesson of the Meditations is not that a Roman emperor had remarkable ideas, but that the "
        "work of living well is done in ordinary hours, by an ordinary person, one judgment at a time.",
        "Keep this book within reach and open it at random. Read a paragraph slowly. Then close it and act. "
        "That is how it was meant to be used.",
    ],
    "APPENDIX_A_TITLE": "Appendix A — The Four-Week Reading and Practice Plan",
    "APPENDIX_A_INTRO": "One question a day for twenty-eight days. Answer in a notebook, not in your head; "
                         "the written sentence is the practice. Return to the book for the passages that "
                         "challenge you most.",
    "APPENDIX_A": [
        ["Week 1 — The foundations", [
            "Day 1 — Which three people have shaped the way I act, and what did I learn from each?",
            "Day 2 — What trait of a person I admire could I borrow for one hour today?",
            "Day 3 — What is one thing I can let go of before noon?",
            "Day 4 — Where am I confusing what is urgent with what is mine to do?",
            "Day 5 — What would a composed version of me say in my next difficult conversation?",
            "Day 6 — Which worry about the future can I set down for an hour?",
            "Day 7 — What did this week show me about my own habits?",
        ]],
        ["Week 2 — Judgement and choice", [
            "Day 8 — What event today did I make worse by the story I told myself about it?",
            "Day 9 — What is actually under my control in the problem in front of me?",
            "Day 10 — Which opinion that I repeat is not really mine?",
            "Day 11 — What would I do differently if I had to explain my choice to a wise friend?",
            "Day 12 — Where can I trade blame for a next step?",
            "Day 13 — What is one small discomfort I can accept without complaint?",
            "Day 14 — What have I learned about my judgements this week?",
        ]],
        ["Week 3 — Action and the common good", [
            "Day 15 — What work in front of me deserves my full attention today?",
            "Day 16 — Who around me is carrying something heavier than I noticed?",
            "Day 17 — What is one thing I can do today that is useful to someone else?",
            "Day 18 — What task have I postponed because it is boring rather than difficult?",
            "Day 19 — How can I do my work today as if it were the last time I did it?",
            "Day 20 — Where can I be more patient with a person who is not like me?",
            "Day 21 — What good habit did I strengthen this week?",
        ]],
        ["Week 4 — Change and readiness", [
            "Day 22 — What change am I resisting that has already begun?",
            "Day 23 — What do I own that owns me?",
            "Day 24 — If today were my last, what would still be left undone that matters?",
            "Day 25 — What will I leave behind in the way I treated people?",
            "Day 26 — Which grudge can I finally put down?",
            "Day 27 — What does the person I want to be do in the next five minutes?",
            "Day 28 — What one sentence from the Meditations will I carry into next month?",
        ]],
    ],
    "APPENDIX_B_TITLE": "Appendix B — The Twelve Books at a Glance",
    "APPENDIX_B_INTRO": "A map of the whole book: the central idea of each book and one act that puts it to work.",
    "APPENDIX_B": [
        [1, "The First Book", "We are the sum of what we have learned from others; name the debts.", "Write the name of one teacher and the trait they gave you."],
        [2, "The Second Book", "Life is spent in the present; stop postponing the work of being good.", "Do the next right thing now, not later."],
        [3, "The Third Book", "It is our opinions, not events, that trouble us.", "Question one verdict you passed today."],
        [4, "The Fourth Book", "The mind can retreat into itself and find a citadel there.", "Take five minutes of deliberate quiet."],
        [5, "The Fifth Book", "Rise to the work of being human; work with others for the common good.", "Do one useful thing before checking your messages."],
        [6, "The Sixth Book", "The ruling part of the soul can turn every obstacle into material.", "Find one obstacle and write what it can teach you."],
        [7, "The Seventh Book", "Change is the law of the universe; adjust your judgement and keep going.", "Let one small change happen without resisting it."],
        [8, "The Eighth Book", "Live well now; the past is gone and the future is not yours to hold.", "Put your attention on this hour's work."],
        [9, "The Ninth Book", "Those who do wrong do it from ignorance; work for the common good anyway.", "Respond to one unkindness with something useful."],
        [10, "The Tenth Book", "Keep the soul in good order; whatever is reasonable is also bearable.", "Simplify one commitment today."],
        [11, "The Eleventh Book", "A reasonable soul knows itself, controls itself, and acts with purpose.", "Name the purpose behind today's main task."],
        [12, "The Twelfth Book", "What you hope to do later, you can enjoy and begin now.", "Begin the thing you keep saving for later."],
    ],
    "APPENDIX_D_TITLE": "Appendix D — Facts and Figures",
    "APPENDIX_D_INTRO": "The record of Marcus's life and of this text, in numbers.",
    "APPENDIX_D": [
        ["Born", "26 April, A.D. 121, in Rome"],
        ["Became emperor", "7 March, A.D. 161"],
        ["Co-emperor", "Lucius Verus (161–169)"],
        ["Reign", "19 years (161–180)"],
        ["Marcomannic Wars", "14 years (166–180)"],
        ["Books in the Meditations", "12"],
        ["Entries (approx.)", "480"],
        ["Words in this English text", "about 67,000"],
        ["Original language", "Greek"],
        ["First printed edition", "1558, Zurich (Wilhelm Xylander)"],
        ["First English translation", "1634 (Meric Casaubon)"],
        ["Translation used here", "George Long, 1862"],
        ["George Long's life", "1800–1879"],
        ["Gutenberg eBook", "#2680"],
        ["Died", "17 March, A.D. 180"],
        ["Age at death", "58"],
        ["Successor", "Commodus"],
        ["Appendices in this edition", "5 (A–F, with C omitted for a single-language text)"],
    ],
    "APPENDIX_C_TITLE": "Appendix C — Key Passages",
    "APPENDIX_C_INTRO": "Passages from the Meditations worth returning to.",
    "APPENDIX_C": [],
    "APPENDIX_E_TITLE": "Appendix F — Practical Worksheet: 30 Checks",
    "APPENDIX_E_INTRO": "Print this page or copy it into a notebook. Tick a box only when the action is actually done.",
    "APPENDIX_E": [
        "□ I wrote down the three people whose habits I am still copying.",
        "□ I named one trait from each and chose one to practise today.",
        "□ I reread Book 2 before starting the week.",
        "□ I noticed one judgement I made about an event and re-examined it.",
        "□ I did the next right thing before looking at my phone.",
        "□ I spent five deliberate minutes alone.",
        "□ I asked myself: is this mine to control?",
        "□ I refused to blame someone for a problem and looked for a next step.",
        "□ I accepted one small discomfort without complaint.",
        "□ I did one useful thing for another person without being asked.",
        "□ I did the boring task instead of postponing it.",
        "□ I worked as if I would not do this task again.",
        "□ I was patient in one conversation with someone unlike me.",
        "□ I let one small change happen without resisting it.",
        "□ I put my attention on the work of this hour.",
        "□ I answered one unkindness with something useful.",
        "□ I simplified one commitment.",
        "□ I named the purpose behind my main task today.",
        "□ I began something I had been saving for later.",
        "□ I put down one grudge.",
        "□ I wrote down one sentence from the Meditations in my own words.",
        "□ I reread my notebook at the end of the week.",
        "□ I acted on the sentence I wrote, not just admired it.",
        "□ I thanked a person who shaped me.",
        "□ I checked my judgements before acting on them.",
        "□ I slept without rehearsing tomorrow's worries.",
        "□ I finished the four-week plan.",
        "□ I chose one practice to keep for the next thirty days.",
        "□ I passed this book on to someone who needs it.",
        "□ I read a paragraph slowly, closed the book, and acted.",
    ],
    "CASES_TITLE": "Appendix E — Three Modern Cases",
    "CASES_INTRO": "Three ordinary situations, read through the Meditations.",
    "CASES": [
        ["Case 1 — The meeting that went wrong",
         "A project manager sends a report with an error; in the meeting her manager criticises her in front of the team. "
         "She is tempted to replay the scene all afternoon. Book 4 says the harm is in her judgement of the event, not "
         "in the words themselves. She writes the error down, corrects it, and asks the manager a factual question about "
         "the deadline. The scene loses its grip because she acts on what is hers to do and leaves the rest."],
        ["Case 2 — The 3 a.m. worry",
         "A man wakes at three in the morning and begins to argue with a problem he cannot solve until business hours. "
         "Book 8 reminds him that just as a sentence is complete when its words are complete, a life is complete in the "
         "present hour. He writes the worry on a card beside the bed, sets the card aside until nine, and returns to sleep. "
         "The problem is not solved at three; it is simply not made worse."],
        ["Case 3 — The insult online",
         "A teacher is mocked in a comment thread and wants to answer at length. Book 6 observes that the best revenge is "
         "not to be like the person who wronged you. She deletes her draft reply, writes a short correction of the false "
         "fact, and closes the thread. The insult belongs to the person who posted it; her character remains hers."],
    ],
}

MEDITATIONS_CHAPTERS = [
    {"title": "The First Book", "en": "Book I of XII",
     "lead": "Marcus begins by naming what he owes to the people who shaped him: family, tutors, friends, and the gods.",
     "note_title": "The First Book in practice — a ledger of debts",
     "note": ["Book I is a catalogue of borrowed virtues. Instead of describing himself as wise or good, Marcus lists "
              "the particular person each quality came from: modesty from his grandfather, patience from his mother, "
              "endurance from a soldier, simplicity from a philosopher. Character, in this view, is not invented; "
              "it is assembled from teachers and then made one's own by practice.",
              "The exercise is easy to copy. Name the people who taught you your best habits, and then ask which of "
              "their lessons you have stopped practising. Gratitude becomes concrete when it turns into a trait you "
              "practise today."],
     "actions": ["Write down three people who shaped your habits and the exact trait each gave you.",
                 "Choose one borrowed trait and practise it deliberately for one hour today.",
                 "Thank one of those people, specifically, for the thing they taught you."]},
    {"title": "The Second Book", "en": "Book II of XII",
     "lead": "A reminder that life is spent in small present moments, and that postponing the work of being good is the real loss.",
     "note_title": "The Second Book in practice — the discipline of time",
     "note": ["Written on campaign, Book II has an urgency that is not despair. Marcus tells himself not to put off "
              "the work of a reasonable life, because the time we have is now. He warns of the habit of treating "
              "today as a rehearsal for a better day that never arrives.",
              "This is a practical morning exercise: decide, before the day begins, that the next action matters more "
              "than the mood you are in. A day is not lost because it is ordinary; it is lost when we refuse to "
              "act in it."],
     "actions": ["Before opening any screen today, write the one thing that deserves your attention now.",
                 "When you feel the urge to postpone, ask: if not now, when?",
                 "Do one small good act today without waiting for a better mood."]},
    {"title": "The Third Book", "en": "Book III of XII",
     "lead": "What disturbs us is not the event but the opinion we form about it — and opinions can be examined.",
     "note_title": "The Third Book in practice — question the verdict",
     "note": ["Book III contains some of the clearest statements of the Stoic theory of judgement: things do not "
              "harm us directly; we add the judgement that they are harmful. Marcus does not say we can choose "
              "everything that happens. He says we can choose the meaning we attach to it, and that this choice "
              "changes what we can do next.",
              "Try it on one ordinary irritation today. State the event without adjectives, then state the opinion "
              "you added. The gap between the two is where your freedom lies."],
     "actions": ["Describe one today's irritation in plain facts only, with no adjectives.",
                 "Write the story you added to those facts and ask whether it is certainly true.",
                 "Choose a response that is useful rather than merely felt."]},
    {"title": "The Fourth Book", "en": "Book IV of XII",
     "lead": "The mind can withdraw into itself and find there a citadel no one else can enter.",
     "note_title": "The Fourth Book in practice — the inner citadel",
     "note": ["Marcus pictures the soul as a fortified place: 'Men seek retreats for themselves, houses in the "
              "country, sea-shores, and mountains; and thou too art wont to desire such things very much. But this "
              "is altogether a mark of the most common sort of men, for it is in thy power whenever thou shalt "
              "choose to retire into thyself.' The retreat he recommends costs nothing and cannot be taken away.",
              "The universe is constant change and life is opinion. If both are true, there is no point in fighting "
              "the weather. Go inside, get your bearing, and come back to the work with a steadier mind."],
     "actions": ["Take five deliberate minutes of quiet, by yourself, without a phone.",
                 "Write one sentence that returns you to your own judgement under pressure.",
                 "When you are next irritated, name the opinion that is doing the damage."]},
    {"title": "The Fifth Book", "en": "Book V of XII",
     "lead": "Get up and do the work of a human being — the work of a reasonable, social animal.",
     "note_title": "The Fifth Book in practice — work and the common good",
     "note": ["Book V opens with the famous passage on being unwilling to rise in the morning: Marcus reminds "
              "himself that he is made for the work of being human, and that complaining about getting out of bed "
              "means turning his back on his own nature. The same chapter links work to the common good: what we do "
              "is done for one another, as hands and feet.",
              "This is not a productivity slogan. It is a reason to see ordinary work as part of a shared life. The "
              "question is not only whether a task is pleasant, but whether it belongs to what a person is for."],
     "actions": ["Before you get up, name the human work you are going to do today.",
                 "Do one useful thing for another person before you do something for yourself.",
                 "Ask of a task: is this part of the work of a reasonable, social animal?"]},
    {"title": "The Sixth Book", "en": "Book VI of XII",
     "lead": "The ruling part of the soul can turn every obstacle into material for action.",
     "note_title": "The Sixth Book in practice — the obstacle is the way",
     "note": ["In Book VI Marcus writes that the best revenge is not to be like the person who wronged you. He "
              "also returns to the theme of the 'ruling faculty': the part of the mind that can examine an "
              "impression, refuse it, and redirect it. What stands in the way of action can become the material of "
              "action if we do not let it stop the mind.",
              "This is the chapter for days when everything goes wrong. The task is not to pretend the obstacle "
              "is pleasant, but to find the next act that uses it instead of merely resisting it."],
     "actions": ["Name one obstacle you met today and write what it makes possible.",
                 "When you want to answer an insult in kind, stop and choose not to be like the person who gave it.",
                 "Pick one difficult task and do the first five minutes of it."]},
    {"title": "The Seventh Book", "en": "Book VII of XII",
     "lead": "Change is the law of the world; adjust your judgement, and what looked like loss can become a path.",
     "note_title": "The Seventh Book in practice — change and opinion",
     "note": ["Book VII is full of short, portable sentences: the universe is transformation, life is opinion; "
              "very little is needed to make a happy life. Marcus is not praising indifference. He is training "
              "himself to stop treating change as a personal betrayal and to attend to what is actually happening.",
              "Most of our suffering about change comes from the story we tell after the event. If we can say "
              "'this too is change', we can go on with our work instead of arguing with reality."],
     "actions": ["Name one change you have been resisting and write down the fact of it, plainly.",
                 "Find one sentence in this book to write on a card and carry today.",
                 "Do the next ordinary task without waiting for a more settled mood."]},
    {"title": "The Eighth Book", "en": "Book VIII of XII",
     "lead": "Live well now: the past is gone, the future is not yours to hold, and this hour is complete in itself.",
     "note_title": "The Eighth Book in practice — the present hour",
     "note": ["Book VIII compares a life to a sentence: as a sentence is complete when its words are complete, a "
              "life is complete at each present moment. The past is behind you and the future is not yet yours. "
              "What remains is the present work of a human being, done well.",
              "This chapter is a corrective to the two great leaks of attention: rehearsing the future and "
              "replaying the past. When you notice one, come back to the sentence you are actually writing."],
     "actions": ["When you notice worry about tomorrow, put your attention on the work of this hour.",
                 "Write one thing you can finish today, and finish it.",
                 "Stop replaying one past conversation; write down what you would do differently next time."]},
    {"title": "The Ninth Book", "en": "Book IX of XII",
     "lead": "Those who do wrong do so from ignorance; work for the common good anyway.",
     "note_title": "The Ninth Book in practice — work for the common good",
     "note": ["Book IX is harder-edged. Marcus calls injustice a kind of impiety, and insists that a reasonable "
              "person works for the common good even when others do not. But he also believes that people act "
              "badly because they mistake what is good; the right response is not hatred but correction and "
              "continued usefulness.",
              "The exercise is to answer one unkindness with something useful. Not because the other person "
              "deserves it, but because your own character is at stake."],
     "actions": ["Think of someone who has wronged you and ask what good they thought they were doing.",
                 "Do one useful thing today for a community you belong to.",
                 "Answer one unkind word with a calm, useful action."]},
    {"title": "The Tenth Book", "en": "Book X of XII",
     "lead": "Keep the soul in good order; whatever is reasonable is also bearable.",
     "note_title": "The Tenth Book in practice — good order",
     "note": ["Book X returns to order: the universe is a well-ordered whole, and a person is a small city whose "
              "health depends on its own order. Marcus reminds himself not to be disgusted or discouraged by the "
              "world, but to keep his own part in good order and to do the work that is in front of him.",
              "The modern version is simplification. Too many commitments, too many opinions, too many things to "
              "answer. The soul in good order has fewer possessions and fewer battles, and does the important "
              "things first."],
     "actions": ["Simplify one commitment this week — decline, defer, or drop it.",
                 "Write the three things that matter most today and ignore the rest until they are done.",
                 "Before a difficult conversation, ask what a reasonable person would say."]},
    {"title": "The Eleventh Book", "en": "Book XI of XII",
     "lead": "A reasonable soul knows itself, controls itself, and acts with purpose.",
     "note_title": "The Eleventh Book in practice — the properties of a reasonable soul",
     "note": ["Book XI lists what a reasonable soul does: it knows itself, it orders itself, it makes itself "
              "useful, and it pursues its own purpose rather than drifting with the crowd. Marcus also warns "
              "against the theatre of virtue — acting well only when someone is watching.",
              "This is a good chapter for working alone. Nobody sees most of what you do. The test is whether "
              "the work is done with purpose and in good order anyway."],
     "actions": ["Name the purpose behind your main task today and write it in one sentence.",
                 "Do one unnoticed good thing where no one can thank you for it.",
                 "Check one habit: are you doing it for its own sake or for an audience?"]},
    {"title": "The Twelfth Book", "en": "Book XII of XII",
     "lead": "What you hope to do later, you can begin to enjoy and possess now.",
     "note_title": "The Twelfth Book in practice — begin now",
     "note": ["The last book reads like a rehearsal. Marcus returns to the oldest themes — death, change, the "
              "common good, the happiness of a life lived according to reason — and repeats them as a person "
              "packs a bag. 'Whatsoever thou doest hereafter aspire unto, thou mayest even now enjoy and possess.'",
              "The end of the book is not an ending but an invitation: begin the thing you keep saving for later, "
              "while you still have the hour in which to begin it."],
     "actions": ["Begin the thing you have been saving for later.",
                 "Write one sentence from the Meditations in your own words and carry it as a motto.",
                 "Read a paragraph slowly, close the book, and act on it."]},
]


# ════════════════════════════════════════════════════════════════════════════
# B. WALDEN — 원문 18장 + 편집 해설
# ════════════════════════════════════════════════════════════════════════════
WALDEN_META = {
    "TITLE": "Walden",
    "SUB": "The Complete Unabridged Text · Eighteen Chapters · English Edition",
    "AUTHOR": "Henry David Thoreau",
    "TRANS": "MoneyArchiveLab edition",
    "PUB": "MoneyArchiveLab",
    "LANG": "en",
    "TRANSLATOR_NOTE_TITLE": "A Note on This Edition",
    "TRANSLATOR_NOTE": [
        "This volume is a single-language English edition of Walden, by Henry David Thoreau. It contains the "
        "complete text of all eighteen chapters as first published in 1854 and reproduced from Project Gutenberg "
        "eBook #205. Nothing has been cut, condensed or rewritten.",
        "Walden is not a manual for living in the woods. It is a report of an experiment: Thoreau built a small "
        "house on the shore of Walden Pond, in Concord, Massachusetts, lived there from 4 July 1845 to "
        "6 September 1847, and kept count of what his life cost and what it gave. The book is an account of that "
        "experiment — of economy, reading, solitude, work, neighbours, and the changing seasons — and an argument "
        "that a person may choose deliberately how to live.",
        "The editorial notes that follow each chapter, and the appendices, were written for this edition. They are "
        "set apart from Thoreau's text and are meant to help a modern reader use the book, not to replace it.",
    ],
    "HOW_TO_READ_TITLE": "How to Read This Book",
    "HOW_TO_READ": [
        ["Read 'Economy' slowly",
         "The first chapter is the longest and the most demanding. It lays out the argument of the whole book: "
         "most of what we call living is a habit we have never examined. Read it in two or three sittings."],
        ["One chapter at a time",
         "After 'Economy', the chapters are short essays on single subjects — reading, solitude, visitors, the "
         "bean-field, the pond, winter, spring. Each stands on its own. Read one and carry its image for a day."],
        ["Keep a notebook",
         "Thoreau was a surveyor and kept records. As you read, note what your own life costs: hours, attention, "
         "money. The book is an invitation to measure, not to imitate."],
        ["The notes and appendices",
         "Each chapter is followed by a short editorial note and three prompts headed Try This Today. The "
         "appendices hold a four-week plan, a chapter summary, a fact sheet, three modern cases and a thirty-item "
         "worksheet."],
    ],
    "HOW_TO_READ_NOTE": "The text follows the 1854 first edition as given in Project Gutenberg eBook #205. "
                        "British spellings in the Gutenberg source have not been altered. "
                        "All editorial material is written for MoneyArchiveLab, 2026.",
    "CHRONO_TITLE": "A Timeline of Henry David Thoreau",
    "CHRONO": [
        ["1817", "Born in Concord, Massachusetts, on 12 July."],
        ["1837", "Graduates from Harvard College; begins keeping a journal that he continues for the rest of his life."],
        ["1838", "Opens a school with his brother John in Concord."],
        ["1842", "John Thoreau dies; Thoreau is deeply affected and writes A Week on the Concord and Merrimack Rivers."],
        ["4 July 1845", "Moves into the cabin he has built on the shore of Walden Pond."],
        ["1846", "Spends a night in jail for refusing to pay a poll tax; later writes Civil Disobedience."],
        ["6 Sept. 1847", "Leaves Walden Pond after two years, two months and two days."],
        ["1849", "Civil Disobedience is published."],
        ["1854", "Walden is published on 9 August, in an edition of 2,000 copies."],
        ["1859", "A Plea for Captain John Brown."],
        ["1862", "Dies in Concord on 6 May, aged 44."],
        ["2026", "This complete English edition, with new editorial notes and reading guide."],
    ],
    "BIO_TITLE": "About Henry David Thoreau",
    "BIO": [
        "Henry David Thoreau (1817–1862) was an American essayist, poet, surveyor and naturalist. He spent most of "
        "his life in and around Concord, Massachusetts, where he walked, kept journals, measured ponds, argued "
        "against slavery, and wrote more than two million words in the notebooks from which his books were built.",
        "Walden is the record of his experiment at the pond and the work by which he is best known. Its influence "
        "has been out of all proportion to its first modest sales: it provided a language for living deliberately "
        "that has been taken up by readers ever since, in every country where people ask what a life is for.",
    ],
    "COPYRIGHT": [
        ["Title", "Walden"],
        ["Author", "Henry David Thoreau (12 July 1817 – 6 May 1862)"],
        ["First published", "Boston: Ticknor and Fields, 1854"],
        ["Text source", "Project Gutenberg eBook #205 (Walden, and On The Duty Of Civil Disobedience)"],
        ["Edition", "2026 English edition · complete unabridged text · MoneyArchiveLab"],
        ["Contents", "Eighteen chapters · editorial notes · reading guide · appendices"],
        ["Rights", "Walden is in the public domain. Editorial notes, appendices and cover of this edition belong to MoneyArchiveLab."],
    ],
    "COPYRIGHT_NOTE": [
        "This book is a single-language English edition. The classical text is the complete text of the eighteen "
        "chapters of Walden as published in 1854. It has not been shortened. Editorial notes and appendices are the "
        "only new material and are set apart from the original text.",
        "Source text: Project Gutenberg eBook #205, Walden, and On The Duty Of Civil Disobedience, by Henry David "
        "Thoreau. Only the Walden portion of that eBook is included here. Project Gutenberg is a registered trademark "
        "and this edition is not affiliated with the Project Gutenberg Literary Archive Foundation.",
    ],
    "SOURCES_TITLE": "Sources",
    "SOURCES": [
        "Project Gutenberg eBook #205 · Walden, and On The Duty Of Civil Disobedience · Henry David Thoreau. https://www.gutenberg.org/ebooks/205",
        "Henry David Thoreau, Walden; or, Life in the Woods (Boston: Ticknor and Fields, 1854).",
        "Editorial notes, reading guide and appendices written for MoneyArchiveLab, 2026.",
    ],
    "CLOSING_TITLE": "A Closing Note",
    "CLOSING": [
        "Thoreau left the pond in 1847 and went on living in Concord, taking walks, writing and keeping his journal. "
        "He did not ask his readers to copy his two years in the woods. He asked them to stop living a life they had "
        "never chosen, and to give an account of what their own life costs.",
        "The last sentences of Walden are as good a place as any to begin: 'The sun is but a morning star.' Close "
        "the book and look at the day in front of you. That day is yours to spend deliberately.",
    ],
    "APPENDIX_A_TITLE": "Appendix A — The Four-Week Reading and Practice Plan",
    "APPENDIX_A_INTRO": "One question a day for twenty-eight days. Write the answer in a notebook. The point is "
                         "to measure your own life, not to imitate Thoreau's.",
    "APPENDIX_A": [
        ["Week 1 — Economy", [
            "Day 1 — What did I spend today, in money and in hours, and on what?",
            "Day 2 — What do I own that I have not used in a year?",
            "Day 3 — Which expense of time would I cut first if I were free to choose?",
            "Day 4 — What is one thing I own that owns me?",
            "Day 5 — What is the real cost of the next thing I plan to buy?",
            "Day 6 — Where am I living by habit rather than by choice?",
            "Day 7 — What did this week show me about what I actually value?",
        ]],
        ["Week 2 — Where I Lived, and Reading", [
            "Day 8 — Where do I feel most awake, and what makes that possible?",
            "Day 9 — Why would I go to the woods — what am I looking for?",
            "Day 10 — What book should I read slowly instead of scrolling?",
            "Day 11 — What did I learn today from something old and well written?",
            "Day 12 — What is one thing I can do with full attention for twenty minutes?",
            "Day 13 — What noise in my life could be turned down?",
            "Day 14 — What did I notice in the ordinary sounds around me this week?",
        ]],
        ["Week 3 — Solitude and Visitors", [
            "Day 15 — When am I most alone, and is it solitude or loneliness?",
            "Day 16 — Who are the three people I would keep to myself if I lived in the woods?",
            "Day 17 — What do I bring to a conversation that is really present?",
            "Day 18 — What visit or meeting could I give my full attention this week?",
            "Day 19 — What do I do when I am alone that I would not admit to others?",
            "Day 20 — What does my neighbour need that I could give?",
            "Day 21 — What did I learn from quiet this week?",
        ]],
        ["Week 4 — Work, seasons and the conclusion", [
            "Day 22 — What work do I do that is honest and useful?",
            "Day 23 — What small task have I been avoiding because it is humble?",
            "Day 24 — What season of my life am I in now, and how might I live it well?",
            "Day 25 — What does the river of change require me to let go?",
            "Day 26 — What 'new clothes' — a new habit — would help me live better?",
            "Day 27 — What would I do if I did not keep pace with anyone else?",
            "Day 28 — What one idea from Walden will I carry into next month?",
        ]],
    ],
    "APPENDIX_B_TITLE": "Appendix B — The Eighteen Chapters at a Glance",
    "APPENDIX_B_INTRO": "A map of Walden: the central idea of each chapter and one act that puts it to work.",
    "APPENDIX_B": [
        [1, "Economy", "Most of what we call living is a habit we never examine.", "Write down what today cost in money and hours."],
        [2, "Where I Lived, and What I Lived For", "I went to the woods to live deliberately and find out what life is.", "Choose one deliberate hour today."],
        [3, "Reading", "Books are the treasured wealth of the world; read them slowly.", "Read twenty pages of a serious book with full attention."],
        [4, "Sounds", "The world speaks in ordinary sounds if we listen.", "Listen to one ordinary sound for a minute."],
        [5, "Solitude", "Being alone can be a kind of company, not a lack.", "Spend twenty minutes alone without a screen."],
        [6, "Visitors", "Three chairs: one for solitude, two for friendship, three for society.", "Give one person your undivided attention."],
        [7, "The Bean-Field", "Work is a form of measurement and thought.", "Do one humble task well."],
        [8, "The Village", "Society asks us to keep up; sometimes we get put in jail.", "Notice one pressure to conform today."],
        [9, "The Ponds", "Walden Pond is a figure of the soul's depth and stillness.", "Look at one piece of water or sky closely."],
        [10, "Baker Farm", "Poverty is often the cost of a borrowed way of living.", "Simplify one expense this week."],
        [11, "Higher Laws", "Animal nature and spiritual discipline both live in us.", "Choose one disciplined act over one impulse."],
        [12, "Brute Neighbors", "The natural world is wild and free; we are part of it.", "Watch one animal or bird attentively."],
        [13, "House-Warming", "A house is warmed by fire, work and the seasons.", "Make one corner of your home warm and orderly."],
        [14, "Former Inhabitants and Winter Visitors", "The past lives in the places we inhabit.", "Remember one person who shaped your home or town."],
        [15, "Winter Animals", "Life goes on beneath the snow, unseen.", "Notice something alive in a cold or quiet place."],
        [16, "The Pond in Winter", "Measure the world honestly; the depths are knowable.", "Write down one fact you observed today."],
        [17, "Spring", "The thaw is a lesson in renewal and the loosening of habit.", "Let one old habit thaw today."],
        [18, "Conclusion", "Only that day dawns to which we are awake.", "Do one thing today as if you were awake for it."],
    ],
    "APPENDIX_D_TITLE": "Appendix D — Facts and Figures",
    "APPENDIX_D_INTRO": "The record of Thoreau's experiment and of this text, in numbers.",
    "APPENDIX_D": [
        ["Born", "12 July 1817, Concord, Massachusetts"],
        ["Harvard College", "Graduated 1837"],
        ["Moved to Walden Pond", "4 July 1845"],
        ["Left Walden Pond", "6 September 1847"],
        ["Time at the pond", "2 years, 2 months, 2 days"],
        ["House at the pond", "Built by Thoreau, about 10 by 15 feet"],
        ["First edition", "9 August 1854, 2,000 copies"],
        ["Chapters in Walden", "18"],
        ["Words in this English text", "about 108,000"],
        ["Text source", "Project Gutenberg eBook #205"],
        ["First publication of Civil Disobedience", "1849"],
        ["Died", "6 May 1862, Concord"],
        ["Age at death", "44"],
        ["Journals kept", "About 39 years, over 2 million words"],
        ["Pond depth (Thoreau's survey)", "102 feet at its deepest point"],
        ["Appendices in this edition", "5 (A–F, with C omitted for a single-language text)"],
    ],
    "APPENDIX_C_TITLE": "Appendix C — Key Passages",
    "APPENDIX_C_INTRO": "Passages from Walden worth returning to.",
    "APPENDIX_C": [],
    "APPENDIX_E_TITLE": "Appendix F — Practical Worksheet: 30 Checks",
    "APPENDIX_E_INTRO": "Print this page or copy it into a notebook. Tick a box only when the action is actually done.",
    "APPENDIX_E": [
        "□ I wrote down what today cost in money and in hours.",
        "□ I listed one thing I own that owns me.",
        "□ I calculated the real cost of the next thing I plan to buy.",
        "□ I read the first chapter of Walden slowly, in more than one sitting.",
        "□ I went for a walk without a destination and noticed what I saw.",
        "□ I chose one deliberate hour today and spent it on purpose.",
        "□ I read twenty pages of a serious book with full attention.",
        "□ I listened to one ordinary sound for a minute.",
        "□ I spent twenty minutes alone without a screen.",
        "□ I gave one person my undivided attention.",
        "□ I did one humble task well.",
        "□ I noticed one pressure to keep up with others.",
        "□ I looked closely at one piece of water or sky.",
        "□ I simplified one expense this week.",
        "□ I chose one disciplined act over one impulse.",
        "□ I watched one animal or bird attentively.",
        "□ I made one corner of my home warm and orderly.",
        "□ I remembered one person who shaped my town or home.",
        "□ I noticed something alive in a cold or quiet place.",
        "□ I wrote down one fact I observed today.",
        "□ I let one old habit thaw.",
        "□ I did one thing today as if I were awake for it.",
        "□ I asked what my own life costs, in hours and attention.",
        "□ I chose one activity by choice rather than habit.",
        "□ I turned down one noise in my life.",
        "□ I spent a meal without a screen.",
        "□ I wrote one sentence from Walden in my own words.",
        "□ I reread my notebook at the end of the week.",
        "□ I acted on the sentence I wrote, not just admired it.",
        "□ I closed the book and looked at the day in front of me.",
    ],
    "CASES_TITLE": "Appendix E — Three Modern Cases",
    "CASES_INTRO": "Three ordinary situations, read through Walden.",
    "CASES": [
        ["Case 1 — The bigger flat",
         "A young couple looks at a bigger flat and checks the price per month. They write down the real cost: an "
         "extra hour of commuting each day and one more stream of work to keep up with. Thoreau's accounting in "
         "'Economy' does not forbid the flat. It asks them to pay for it with their whole life, not just their "
         "salary. They choose a smaller flat nearer work and keep the hour."],
        ["Case 2 — The notification habit",
         "A man finds himself checking his phone forty times an hour. In 'Where I Lived, and What I Lived For', "
         "Thoreau says he went to the woods to live deliberately. The man tries one deliberate hour: phone in a "
         "drawer, one task on the desk. The hour is not a retreat from life; it is a decision about what he wants "
         "his attention to be spent on."],
        ["Case 3 — The neighbour's deed",
         "A woman hears a neighbour is ill and hesitates because they have never spoken. In 'Visitors', Thoreau "
         "counts three chairs — one for solitude, two for friendship, three for society. She takes a pot of soup "
         "to the door. The act is small, and it makes the street a place where people live together, not just side "
         "by side."],
    ],
}

WALDEN_CHAPTERS = [
    {"title": "Economy", "en": "Chapter 1 of 18",
     "lead": "Thoreau's opening account of what a life costs and why most people never stop to ask.",
     "note_title": "Chapter 1 in practice — the ledger of a life",
     "note": ["'Economy' is the longest chapter of Walden and the argument on which the rest rests. Thoreau looks at "
              "the ordinary necessities of life — food, shelter, clothing, fuel — and asks what they really cost in "
              "time and freedom. Many of the 'necessities' of a modern life, he argues, are inherited habits that "
              "have never been examined.",
              "The chapter is often misread as a programme for poverty. It is an audit. Before you can choose how to "
              "live, you need to know what your present way of living costs you."],
     "actions": ["Write down what today cost you in money and in hours.",
                 "List one thing you own that you have not used in a year.",
                 "Calculate the real cost of the next thing you plan to buy."]},
    {"title": "Where I Lived, and What I Lived For", "en": "Chapter 2 of 18",
     "lead": "'I went to the woods because I wished to live deliberately.'",
     "note_title": "Chapter 2 in practice — living deliberately",
     "note": ["This chapter states the purpose of the whole experiment: to live deliberately, to front only the "
              "essential facts of life, and to see whether it could teach anything he had not learned. Thoreau "
              "describes buying the land, living there a year before building, and the morning hour when 'all "
              "intelligible things return to their original state of being'.",
              "The lesson is not that everyone should live in the woods. It is that a life can be chosen rather "
              "than received, even if only for an hour a day."],
     "actions": ["Choose one deliberate hour today and decide ahead of time what it is for.",
                 "Go for a walk with no destination and notice what you see.",
                 "Write down the one thing you would do if you lived deliberately for a week."]},
    {"title": "Reading", "en": "Chapter 3 of 18",
     "lead": "Books are the treasured wealth of the world, read in the right spirit and with full attention.",
     "note_title": "Chapter 3 in practice — reading slowly",
     "note": ["Thoreau argues that most reading is a kind of light entertainment and that the great books require "
              "the reader to learn the language they were written in and to read as seriously as the author wrote. "
              "'It is not all books that are as dull as their readers.'",
              "For a modern reader the point is less about dead languages than about attention: a few pages read "
              "slowly with the mind awake are worth more than a stream of headlines."],
     "actions": ["Read twenty pages of a serious book today with no phone nearby.",
                 "Write one sentence that changed how you see something.",
                 "Choose one book to read slowly over the next month."]},
    {"title": "Sounds", "en": "Chapter 4 of 18",
     "lead": "The world speaks in ordinary sounds — a railway, an owl, a bell — if we listen.",
     "note_title": "Chapter 4 in practice — listening",
     "note": ["Thoreau sits in his doorway from dawn and hears the railroad, the songs of birds, the distant "
              "evening bells, and the owl's call at night. He is not escaping the world's noise; he is listening "
              "to it closely enough to hear what it is.",
              "The practice is simple: for one minute, stop and listen to the nearest ordinary sound."],
     "actions": ["Listen to one ordinary sound for a full minute today.",
                 "Turn down one source of noise in your home.",
                 "Write down three sounds you heard today that you usually ignore."]},
    {"title": "Solitude", "en": "Chapter 5 of 18",
     "lead": "Being alone can be a kind of company, not a lack.",
     "note_title": "Chapter 5 in practice — good solitude",
     "note": ["Thoreau distinguishes solitude from loneliness. He is alone at the pond and finds the place full: "
              "the company of the wind, the water, the seasons. 'I am no more lonely than a single mullein or "
              "dandelion in a pasture.'",
              "Most people cannot live alone in the woods, but everyone can practise a little good solitude — a "
              "walk, a quiet hour, a meal without a screen."],
     "actions": ["Spend twenty minutes alone today without a screen.",
                 "Ask whether your time alone feels like solitude or like loneliness.",
                 "Write one sentence about what you notice when you are by yourself."]},
    {"title": "Visitors", "en": "Chapter 6 of 18",
     "lead": "Three chairs: one for solitude, two for friendship, three for society.",
     "note_title": "Chapter 6 in practice — presence with people",
     "note": ["Thoreau describes the visitors who came to the cabin — hunters, farmers, a poet, a runaway slave "
              "— and the conversation that is possible when people meet without ceremony. He keeps three chairs "
              "by the door, and says that when many visitors came they sat on the boards.",
              "The modern question is not how many people you know but how present you are with the person in "
              "front of you."],
     "actions": ["Give one person your undivided attention today.",
                 "Have one conversation without checking your phone.",
                 "Ask someone a question you have not asked before."]},
    {"title": "The Bean-Field", "en": "Chapter 7 of 18",
     "lead": "Thoreau's two acres of beans: work, measurement, and the value of humble labour.",
     "note_title": "Chapter 7 in practice — humble work",
     "note": ["Thoreau plants beans, counts the rows and the cost, and reflects on what work means. He finds that "
              "the labour is not only a way to eat; it is a discipline of attention. His bean-field is not a "
              "pastoral idyll but a place of honest measurement: he keeps the accounts of what it yielded.",
              "The chapter asks what honest work we do with our hands and what it teaches us."],
     "actions": ["Do one humble task today well.",
                 "Work for twenty minutes without multitasking.",
                 "Write down one thing you made or fixed today."]},
    {"title": "The Village", "en": "Chapter 8 of 18",
     "lead": "Society asks us to keep up; Thoreau walks to the village, hears the news, and is once put in jail.",
     "note_title": "Chapter 8 in practice — the society we choose",
     "note": ["In the village Thoreau meets the 'latest intelligence' and the constant traffic of opinion. He "
              "does not condemn the village; he visits it and returns to the pond. He also tells of being put in "
              "jail for a night after refusing to pay the poll tax — an event that led to Civil Disobedience.",
              "The practical question is which of society's demands you choose to meet, and which you leave behind "
              "when you walk back home."],
     "actions": ["Notice one pressure to conform today.",
                 "Choose one piece of news to skip and spend the time on something else.",
                 "Ask what you would refuse to do even if everyone else did it."]},
    {"title": "The Ponds", "en": "Chapter 9 of 18",
     "lead": "Walden Pond — its water, its colours, its stillness — as a figure of the soul.",
     "note_title": "Chapter 9 in practice — depth and stillness",
     "note": ["Thoreau describes the pond in detail: how it looks in different lights, its bottom, its purity, "
              "its depth. He calls it 'a perfect forest mirror' and says that natural objects have a power to "
              "restore us when we are tired.",
              "The chapter is an invitation to look closely at one natural thing instead of glancing at many."],
     "actions": ["Look closely at one piece of water or sky for two minutes today.",
                 "Sketch or describe three colours in the natural world today.",
                 "Take a walk to a place with water or open sky."]},
    {"title": "Baker Farm", "en": "Chapter 10 of 18",
     "lead": "A visit to an Irish labourer and his family — and a reflection on the cost of borrowed ways of living.",
     "note_title": "Chapter 10 in practice — the price of another's life",
     "note": ["Thoreau visits John Field, an Irish labourer who lives in a borrowed, leaking house and works hard "
              "to keep up. He urges him to simplify, to fish and walk, rather than take on more debt. Field does "
              "not change his life, and Thoreau leaves with humility about how hard it is to step out of the "
              "habits we inherit.",
              "The chapter is a warning against living a life that looks ordinary and costs more than we know."],
     "actions": ["Name one expense you keep because it is what people like you 'do'.",
                 "Simplify one expense this week.",
                 "Ask who benefits from one habit you have never questioned."]},
    {"title": "Higher Laws", "en": "Chapter 11 of 18",
     "lead": "Animal nature and spiritual discipline both live in us.",
     "note_title": "Chapter 11 in practice — discipline and appetite",
     "note": ["Thoreau writes about the wildness in human nature and the discipline that can purify it: not by "
              "denying the body but by directing its appetites. He describes the joy of a higher, more spiritual "
              "way of living and his own struggle to live it.",
              "The practice is to choose one disciplined act over one impulse, and to notice how that changes "
              "the rest of the day."],
     "actions": ["Choose one disciplined act over one impulse today.",
                 "Eat one meal slowly and without distraction.",
                 "Notice one moment when appetite or mood drove a choice, and write it down."]},
    {"title": "Brute Neighbors", "en": "Chapter 12 of 18",
     "lead": "The woodchuck, the ants, the loon: the wild world around the cabin is busy and free.",
     "note_title": "Chapter 12 in practice — attention to the wild",
     "note": ["Thoreau watches a battle between two colonies of ants with the seriousness of a historian, watches "
              "a loon dive and surface on the pond, and describes the wildness of the creatures around him. He "
              "insists that his neighbours are not only human.",
              "The practice is to watch one living thing attentively, without hurry."],
     "actions": ["Watch one animal, bird or insect attentively for two minutes.",
                 "Notice one wild thing in your street or park today.",
                 "Write three sentences about something in nature you saw today."]},
    {"title": "House-Warming", "en": "Chapter 13 of 18",
     "lead": "Finishing the cabin, plastering the walls, and making a home warm against the coming winter.",
     "note_title": "Chapter 13 in practice — making a home",
     "note": ["Thoreau finishes his chimney and plastered walls before the cold came. The chapter is about the "
              "pleasure of making a dwelling with your own hands and the warmth that is earned rather than "
              "bought. He prepares for winter as a season of quiet and reflection.",
              "The modern home is rarely built by hand, but it can still be made warm and orderly in one corner."
              ],
     "actions": ["Make one corner of your home warm and orderly today.",
                 "Fix one small thing at home that you have been putting off.",
                 "Prepare for the week ahead with one act of order."]},
    {"title": "Former Inhabitants and Winter Visitors", "en": "Chapter 14 of 18",
     "lead": "The people who lived by the pond before him, and the friends who came through the winter snow.",
     "note_title": "Chapter 14 in practice — the past and the guests",
     "note": ["Thoreau recovers the memory of former residents around Walden Pond — people whose homes have "
              "faded into the landscape — and describes the visitors who came through the winter: a poet, a "
              "philosopher, a farmer. The chapter is about the continuity of life in a place and the value of "
              "conversation.",
              "The practice is to remember the people who shaped your home or town, and to make time for the "
              "visitors who come."],
     "actions": ["Remember one person who shaped your home or town and write their name.",
                 "Invite or visit one person this week.",
                 "Ask an older person about the place where you live."]},
    {"title": "Winter Animals", "en": "Chapter 15 of 18",
     "lead": "Life goes on beneath the snow: squirrels, foxes, owls and the neighbours of winter.",
     "note_title": "Chapter 15 in practice — life in a quiet season",
     "note": ["Thoreau watches the winter animals that visit the clearing: red squirrels, a fox, owls, a rabbit. "
              "The woods are not dead in winter; they are alive in a different key. He finds the cold season a "
              "good time for observation.",
              "The practice is to look for life in a cold or quiet place."],
     "actions": ["Notice something alive in a cold or quiet place today.",
                 "Take a short walk in a season you usually avoid.",
                 "Write one sentence about something that surprised you in nature."]},
    {"title": "The Pond in Winter", "en": "Chapter 16 of 18",
     "lead": "The frozen pond; Thoreau measures its depth and finds the world knowable.",
     "note_title": "Chapter 16 in practice — measure what you see",
     "note": ["Thoreau describes fishing through the ice, the sounds of the frozen pond, and his survey of its "
              "depth: he drops a line and stone and finds the bottom at a hundred and two feet. He compares the "
              "unknown to a pond whose bottom can be measured by an honest line.",
              "The practice is to write down one fact you actually observed today."],
     "actions": ["Write down one fact you observed today instead of an opinion.",
                 "Measure something you have only guessed at.",
                 "Keep a one-line record of the weather for a week."]},
    {"title": "Spring", "en": "Chapter 17 of 18",
     "lead": "The thaw: ice on the pond melts, the earth loosens, and life begins again.",
     "note_title": "Chapter 17 in practice — the thaw",
     "note": ["The chapter opens with the breaking up of the ice and the rushing of water. Thoreau sees in the "
              "thaw a lesson about renewal: the earth and the soul both loosen when the season turns. He describes "
              "the banks and the first green shoot as a form of resurrection.",
              "The practice is to let one old habit thaw."],
     "actions": ["Let one old habit or grudge thaw today.",
                 "Take a walk and look for the first sign of the season.",
                 "Write down one thing you would like to begin again."]},
    {"title": "Conclusion", "en": "Chapter 18 of 18",
     "lead": "The experiment ends; the argument begins: only that day dawns to which we are awake.",
     "note_title": "Chapter 18 in practice — wake up",
     "note": ["Thoreau leaves the pond and draws the lessons together. He warns against imitation — walking the "
              "path of another, keeping pace with those beside you — and urges his reader to follow his own "
              "bent. 'If a man does not keep pace with his companions, perhaps it is because he hears a different "
              "drum.'",
              "The book ends not with the woods but with the morning: 'The sun is but a morning star.' The "
              "practical instruction is to be awake for the day in front of you."],
     "actions": ["Do one thing today as if you were fully awake for it.",
                 "Ask yourself: whose drum am I marching to?",
                 "Write the last sentence of Walden in your own words."]},
]


# ════════════════════════════════════════════════════════════════════════════
# 조립 — Gutenberg 원문을 장별 본문으로 채워 content.py · manifest.json 저장
# ════════════════════════════════════════════════════════════════════════════
ORDINALS = ["FIRST", "SECOND", "THIRD", "FOURTH", "FIFTH", "SIXTH",
            "SEVENTH", "EIGHTH", "NINTH", "TENTH", "ELEVENTH", "TWELFTH"]
WALDEN_TITLES = ["Economy", "Where I Lived, and What I Lived For", "Reading", "Sounds", "Solitude", "Visitors",
                 "The Bean-Field", "The Village", "The Ponds", "Baker Farm", "Higher Laws", "Brute Neighbors",
                 "House-Warming", "Former Inhabitants and Winter Visitors", "Winter Animals", "The Pond in Winter",
                 "Spring", "Conclusion"]


def parse_meditations(slug: str):
    raw = fetch_source(slug)
    body = split_body(raw, slug)
    lines = body.split("\n")
    # 소개(George Long) — 목차의 INTRODUCTION 이 아니라 본문의 INTRODUCTION(마지막 것)부터 THE FIRST BOOK 전까지
    i_first = next(i for i, l in enumerate(lines) if l.strip() == "THE FIRST BOOK")
    i_intro = max(i for i, l in enumerate(lines[:i_first]) if l.strip() == "INTRODUCTION")
    intro = paras("\n".join(lines[i_intro + 1:i_first]))
    idx = [next(i for i, l in enumerate(lines) if l.strip() == "THE %s BOOK" % o) for o in ORDINALS]
    idx.append(next(i for i in range(idx[-1] + 1, len(lines)) if lines[i].strip() == "APPENDIX"))
    chapters = []
    for k, o in enumerate(ORDINALS):
        ch_paras = paras("\n".join(lines[idx[k] + 1:idx[k + 1]]))
        meta = dict(MEDITATIONS_CHAPTERS[k])
        meta.update({"num": k + 1, "body": ch_paras})
        chapters.append(meta)
    return intro, chapters


def parse_walden(slug: str):
    raw = fetch_source(slug)
    body = split_body(raw, slug)
    lines = body.split("\n")
    wal = [i for i, l in enumerate(lines) if l.strip() == "WALDEN"]
    start = wal[-1]
    pos = []
    for t in WALDEN_TITLES:
        cand = next(i for i in range(start, len(lines)) if lines[i].strip() == t)
        pos.append(cand)
        start = cand + 1
    end = next(i for i in range(pos[-1], len(lines)) if lines[i].strip() == "ON THE DUTY OF CIVIL DISOBEDIENCE")
    chapters = []
    for k, t in enumerate(WALDEN_TITLES):
        stop = pos[k + 1] if k + 1 < len(pos) else end
        ch_paras = paras("\n".join(lines[pos[k] + 1:stop]))
        meta = dict(WALDEN_CHAPTERS[k])
        meta.update({"num": k + 1, "body": ch_paras})
        chapters.append(meta)
    return [], chapters


def build_payload(slug: str) -> tuple[dict, list[dict], dict]:
    if slug == "meditations-en":
        intro, chapters = parse_meditations(slug)
        payload = dict(MEDITATIONS_META)
        payload["TRANSLATOR_NOTE"] = intro
        manifest = {
            "slug": slug, "id": "gb-meditations-en", "gid": 2680, "rank": 20, "downloads": 28732,
            "lang": "en", "edition_lang": "en", "single_volume": True,
            "title_en": "Meditations", "title_ko": "명상록 (영어 완본)",
            "author_en": "Marcus Aurelius", "author_ko": "마르쿠스 아우렐리우스",
            "year": "c. 170–180 AD", "theme": "selfhelp", "unit": "Book",
            "price_cents": 900, "currency": "usd", "price_label": "$9",
            "voice": "en-US-GuyNeural", "file_prefix": "Meditations-MarcusAurelius-Complete-English-Edition",
            "zip_slug": "meditations-en-audiobook", "short": "meditations-en",
            "meta_title": "Meditations — The Complete Unabridged English Edition (12 Books) · $9",
            "meta_desc": "Marcus Aurelius, Meditations — the complete unabridged text of all 12 books in George "
                         "Long's 1862 English translation, with new practical notes, a four-week plan, and more. "
                         "PDF + EPUB + English audiobook. $9.",
            "pain": "Most editions of Meditations are selections. You want the whole notebook, in English, in one clean volume.",
            "outcomes": ["All twelve books in the complete, unabridged George Long translation",
                         "A short practical note and three Try This Today prompts after every book",
                         "100+ page single-language English PDF, EPUB and English-voice audiobook"],
            "value": "Complete English edition · 12 books · PDF + EPUB + English audiobook MP3 · reading guide",
            "tags": ["Meditations", "Marcus Aurelius", "Stoicism", "classic", "English edition", "audiobook",
                     "public domain", "complete text"],
            "i18n": {
                "ko": {"title": "Meditations (명상록) — 영어 완역 완본 · 12권 전체", "pain": "대부분의 명상록 판본은 발췌본입니다. 12권 전체를 영어 원문 그대로, 한 권의 단일 언어 판본으로 읽으세요.",
                       "outcomes": ["조지 롱 1862년 영역본 12권 전체 무삭제 수록", "각 권 끝에 새로 쓴 실전 해설과 오늘 해볼 것 3개",
                                    "100쪽 이상 영어 단일 언어 PDF·EPUB + 영어 음성 오디오북"],
                       "value": "영어 완본 · 12권 · PDF + EPUB + 영어 오디오북 MP3 · 읽기 가이드"},
                "ja": {"title": "Meditations（自省録）英語完全版 — 全12巻・無削除", "pain": "多くの『自省録』は抜粋版です。12巻全体を英語原文のまま、1冊の単一言語版で読めます。",
                       "outcomes": ["ジョージ・ロング1862年英訳の全12巻を無削除で収録", "各巻末に新たに書いた実践ノートとTodayの3つの問い",
                                    "100ページ超の英語単一言語PDF・EPUB＋英語音声オーディオブック"],
                       "value": "英語完全版 · 12巻 · PDF + EPUB + 英語オーディオブックMP3 · 読書ガイド"},
                "es": {"title": "Meditations (Meditaciones) — edición completa en inglés · 12 libros", "pain": "La mayoría de las ediciones de Meditaciones son selecciones. Aquí tienes el cuaderno completo, en inglés y en un solo volumen.",
                       "outcomes": ["Los doce libros completos en la traducción de George Long (1862), sin abreviar", "Una nota práctica y tres propuestas Try This Today tras cada libro",
                                    "PDF y EPUB de más de 100 páginas en inglés + audiolibro en inglés"],
                       "value": "Edición completa en inglés · 12 libros · PDF + EPUB + audiolibro en inglés"},
                "zh": {"title": "Meditations（沉思录）英文完整版 — 十二卷无删节", "pain": "多数《沉思录》版本都是选编。这里是十二卷全文，英文原文，一册单一语言版本。",
                       "outcomes": ["乔治·朗 1862 年英译本十二卷完整无删节", "每卷末有新写的实践笔记与三个今天可做的小练习",
                                    "100 页以上英文单一语言 PDF、EPUB 与英文语音有声书"],
                       "value": "英文完整版 · 十二卷 · PDF + EPUB + 英文有声书 MP3 · 阅读指南"},
                "de": {"title": "Meditations (Selbstbetrachtungen) — vollständige englische Ausgabe · 12 Bücher", "pain": "Die meisten Ausgaben der Selbstbetrachtungen sind Auszüge. Hier steht das ganze Notizbuch auf Englisch in einem Band.",
                       "outcomes": ["Alle zwölf Bücher ungekürzt in George Longs Übersetzung von 1862", "Nach jedem Buch eine praktische Notiz und drei Try This Today-Fragen",
                                    "Über 100 Seiten englische PDF, EPUB und englisches Hörbuch"],
                       "value": "Vollständige englische Ausgabe · 12 Bücher · PDF + EPUB + englisches Hörbuch"},
                "fr": {"title": "Meditations (Pensées pour moi-même) — édition anglaise complète · 12 livres", "pain": "La plupart des éditions des Pensées sont des extraits. Voici le carnet complet, en anglais, en un seul volume.",
                       "outcomes": ["Les douze livres complets dans la traduction de George Long (1862), sans coupure", "Une note pratique et trois propositions Try This Today après chaque livre",
                                    "PDF et EPUB de plus de 100 pages en anglais + livre audio en anglais"],
                       "value": "Édition anglaise complète · 12 livres · PDF + EPUB + livre audio anglais"},
            },
        }
        return payload, chapters, manifest
    if slug == "walden-en":
        _intro, chapters = parse_walden(slug)
        payload = dict(WALDEN_META)
        manifest = {
            "slug": slug, "id": "gb-walden-en", "gid": 205, "rank": 17, "downloads": 29621,
            "lang": "en", "edition_lang": "en", "single_volume": True,
            "title_en": "Walden", "title_ko": "월든 (영어 완본)",
            "author_en": "Henry David Thoreau", "author_ko": "헨리 데이비드 소로",
            "year": "1854", "theme": "home", "unit": "Chapter",
            "price_cents": 900, "currency": "usd", "price_label": "$9",
            "voice": "en-US-AriaNeural", "file_prefix": "Walden-HenryDavidThoreau-Complete-English-Edition",
            "zip_slug": "walden-en-audiobook", "short": "walden-en",
            "meta_title": "Walden — The Complete Unabridged English Edition (18 Chapters) · $9",
            "meta_desc": "Henry David Thoreau, Walden — the complete unabridged text of all 18 chapters in "
                         "English, with new practical notes, a four-week plan, and more. PDF + EPUB + English "
                         "audiobook. $9.",
            "pain": "You have read the quotations. Now read the whole book that made them famous, in one clean English volume.",
            "outcomes": ["All eighteen chapters of Walden in the complete, unabridged English text",
                         "A short practical note and three Try This Today prompts after every chapter",
                         "100+ page single-language English PDF, EPUB and English-voice audiobook"],
            "value": "Complete English edition · 18 chapters · PDF + EPUB + English audiobook MP3 · reading guide",
            "tags": ["Walden", "Henry David Thoreau", "classic", "English edition", "audiobook", "simple living",
                     "public domain", "complete text"],
            "i18n": {
                "ko": {"title": "Walden (월든) — 영어 완역 완본 · 18장 전체", "pain": "인용문만 봤다면, 이제 그 책 전체를 깨끗한 영어 단일 언어 판본으로 읽어 보세요.",
                       "outcomes": ["월든 18장 전체를 무삭제 영어 원문으로 수록", "각 장 끝에 새로 쓴 실전 해설과 오늘 해볼 것 3개",
                                    "100쪽 이상 영어 단일 언어 PDF·EPUB + 영어 음성 오디오북"],
                       "value": "영어 완본 · 18장 · PDF + EPUB + 영어 오디오북 MP3 · 읽기 가이드"},
                "ja": {"title": "Walden（ウォールデン）英語完全版 — 全18章・無削除", "pain": "名言だけを読んできたあなたへ。この一冊で、英語原文の全18章をそのまま読めます。",
                       "outcomes": ["『ウォールデン』全18章を無削除の英語原文で収録", "各章末に新たに書いた実践ノートとTodayの3つの問い",
                                    "100ページ超の英語単一言語PDF・EPUB＋英語音声オーディオブック"],
                       "value": "英語完全版 · 18章 · PDF + EPUB + 英語オーディオブックMP3 · 読書ガイド"},
                "es": {"title": "Walden — edición completa en inglés · 18 capítulos", "pain": "Has leído las citas; ahora lee el libro completo que las hizo célebres, en un solo volumen en inglés.",
                       "outcomes": ["Los dieciocho capítulos de Walden completos, sin abreviar", "Una nota práctica y tres propuestas Try This Today tras cada capítulo",
                                    "PDF y EPUB de más de 100 páginas en inglés + audiolibro en inglés"],
                       "value": "Edición completa en inglés · 18 capítulos · PDF + EPUB + audiolibro en inglés"},
                "zh": {"title": "Walden（瓦尔登湖）英文完整版 — 十八章无删节", "pain": "读过那些名句，现在读整本书——干净的英文单一语言版本。",
                       "outcomes": ["《瓦尔登湖》十八章全文英文原文完整收录", "每章末有新写的实践笔记与三个今天可做的小练习",
                                    "100 页以上英文单一语言 PDF、EPUB 与英文语音有声书"],
                       "value": "英文完整版 · 十八章 · PDF + EPUB + 英文有声书 MP3 · 阅读指南"},
                "de": {"title": "Walden — vollständige englische Ausgabe · 18 Kapitel", "pain": "Sie kennen die Zitate — jetzt das ganze Buch, das sie berühmt gemacht hat, in einem Band auf Englisch.",
                       "outcomes": ["Alle achtzehn Kapitel von Walden ungekürzt auf Englisch", "Nach jedem Kapitel eine praktische Notiz und drei Try This Today-Fragen",
                                    "Über 100 Seiten englische PDF, EPUB und englisches Hörbuch"],
                       "value": "Vollständige englische Ausgabe · 18 Kapitel · PDF + EPUB + englisches Hörbuch"},
                "fr": {"title": "Walden — édition anglaise complète · 18 chapitres", "pain": "Vous connaissez les citations ; lisez maintenant le livre entier qui les a rendues célèbres, en un volume anglais.",
                       "outcomes": ["Les dix-huit chapitres de Walden complets, sans coupure", "Une note pratique et trois propositions Try This Today après chaque chapitre",
                                    "PDF et EPUB de plus de 100 pages en anglais + livre audio en anglais"],
                       "value": "Édition anglaise complète · 18 chapitres · PDF + EPUB + livre audio anglais"},
            },
        }
        return payload, chapters, manifest
    raise SystemExit("unknown slug: %s" % slug)


def write_book(slug: str) -> dict:
    payload, chapters, manifest = build_payload(slug)
    payload["CHAPTERS"] = chapters
    out_dir = os.path.join(BOOKS, slug)
    os.makedirs(out_dir, exist_ok=True)
    # content.py — JSON 리터럴을 globals() 로 펼쳐 load_book 이 읽게 한다
    js = json.dumps(payload, ensure_ascii=False)
    assert "'''" not in js
    with open(os.path.join(out_dir, "content.py"), "w", encoding="utf-8") as f:
        f.write("# -*- coding: utf-8 -*-\n")
        f.write('"""%s — Project Gutenberg 원문 완본 + 편집 해설 (자동 생성: scripts/classics_gutenberg_en.py).\n' % slug)
        f.write("한 파일 = 한 언어(en). 다른 언어 판본은 별도 파일(_ko 등)로 만들며 섞지 않는다.\"\"\"\n")
        f.write("import json as _json\n")
        f.write("globals().update(_json.loads(r'''" + js + "'''))\n")
    with open(os.path.join(out_dir, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
        f.write("\n")
    words = sum(len(p.split()) for c in chapters for p in c["body"])
    return {"slug": slug, "chapters": len(chapters), "body_words": words,
            "content_bytes": os.path.getsize(os.path.join(out_dir, "content.py"))}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("slugs", nargs="*")
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args(argv)
    slugs = list(SOURCES) if a.all or not a.slugs else a.slugs
    for s in slugs:
        print(json.dumps(write_book(s), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
