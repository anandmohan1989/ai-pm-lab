# AI PM Lab

Hands-on AI experiments by a product manager. Each project asks a product question, builds the systems needed to answer it, measures them, and ends in a recommendation a PM can use.

## Projects

| Project | Product question | Status |
|---|---|---|
| [content-topic-scout](content-topic-scout/) | Can an AI agent scout weekly reel ideas for a niche creator (Indian retirees, personal finance), and how do you *know* its ideas are good? Agent loop, tracing, memory, code-check evals and an LLM judge calibrated on the creator's ratings. | Done: judge 👍 44% → 78%, cost per run $0.69 → $0.40 |
| [voice-pipeline-vs-duplex](voice-pipeline-vs-duplex/) | Cascaded voice pipeline (STT → LLM → TTS) vs full-duplex speech models (Moshi): what do you gain and lose, and which fits which product? 57 labelled calls, same GPU, same referee, use-case matrix, research on Gemini 4 Live / GPT-Live. | Done: pipeline wins all 15 use cases today (43/46 correct vs 19–23/46); duplex replies 10–30× faster |
| [agent-evals-lab](agent-evals-lab/) | How do serious teams evaluate a tool-using agent beyond "did the answer look right", and turn evals into release decisions? A support agent for a mock Indian store, graded in five layers: golden set, trajectory, LLM judge, tools and chaos, long-chat memory. | Done: outcome checks flag 1.4% of conversations, the path check and judge find ~10× more (14% say something untrue); a retry layer lifts tasks done at 50% failure from 67% to 87%; full history + caching keeps a turn-2 rule 96% of the time at $0.006 a chat |
| [tiny-gpt-for-hinglish](https://github.com/anandmohan1989/tiny-gpt-for-hinglish) (own repo) | What does Hinglish cost in today's tokenizers, and what does it take to build a language model for it from scratch? Hand-written BPE tokenizer and transformer, trained on 11M Hinglish tweets on an M1 and a rented RTX 4090, then opened up to see what it learned. | Done: own tokenizer needs 1.41 tokens per Hinglish word vs GPT-4's 1.58 with a 25× smaller vocabulary; 27M-parameter model, final GPU run 20 min for about $0.45; more data beat model changes |
