// A free language model that runs inside the browser (WebGPU), for sentences the word lists do not understand.
// The model itself sends nothing out (the browser's speech recognition may). It only suggests: see suggestionOf for what the robot does with it.
import { ACTION_TEXT } from './cuecordia.js';

const WEBLLM = 'https://cdn.jsdelivr.net/npm/@mlc-ai/web-llm@0.2.89/+esm';

// the one the page offers; sizes are the download as published by WebLLM
export const MODEL = { id: 'Qwen3.5-2B-q4f16_1-MLC', name: 'Qwen 3.5 2B', megabytes: 1100 };

export const ACTIONS = ['go', 'come_here', 'forward', 'backward', 'stop', 'none'];

const PLACES = {
  home: "the robot's own charging dock in the lobby (base, battery, recharging)",
  corridor: 'the hallway that connects the rooms',
  living_room: 'the living room or lounge, where the sofa is',
  kitchen: 'the kitchen, where food is cooked and water is',
  meeting_room: 'the meeting room or office, where meetings are held',
  table_left: 'the west table in the living room, beside the sofa',
  table_right: 'the east table in the living room, the coffee table',
  kitchen_table: 'the table in the kitchen, where people eat',
  meeting_table: 'the big table in the meeting room',
};

const SYSTEM = `You work out what a person wants a small home robot to do. They may speak any language.
Answer only with JSON: {"action": ..., "place": ...}.

action:
- "go": they ask the robot to move to one of the places below
- "come_here": they want the robot to come to them
- "forward" / "backward": they want it to move a little ahead / back from where it is
- "stop": they want it to stop, wait, or stay where it is
- "none": anything else. Small talk, questions, remarks, and telling the robot NOT to go somewhere are all "none".

place (only for "go", otherwise "none"):
${Object.entries(PLACES).map(([k, v]) => `- "${k}": ${v}`).join('\n')}

When unsure, answer "none".`;

const EXAMPLES = [
  ['could you pop over to the place where we make coffee', 'go', 'kitchen'],
  ['you look tired, head back to your charger', 'go', 'home'],
  ['Mình đứng đây này, qua đây đi', 'come_here', 'none'],
  ['whoa, hold it right there', 'stop', 'none'],
  ['easy now, not another inch', 'stop', 'none'],
  ['get yourself closer to where I am', 'come_here', 'none'],
  ['move up just a little', 'forward', 'none'],
  ['give me some room, roll away a bit', 'backward', 'none'],
  ['do you like it here?', 'none', 'none'],
  ['mejor no vayas a la cocina', 'none', 'none'],
  ['I was in the meeting room this morning', 'none', 'none'],
];

export function messages(text) {
  return [
    { role: 'system', content: SYSTEM },
    ...EXAMPLES.flatMap(([said, action, place]) => [
      { role: 'user', content: said }, { role: 'assistant', content: JSON.stringify({ action, place }) }]),
    { role: 'user', content: text.slice(0, 300) },
  ];
}

const SCHEMA = JSON.stringify({
  type: 'object',
  properties: { action: { type: 'string', enum: ACTIONS }, place: { type: 'string', enum: [...Object.keys(PLACES), 'none'] } },
  required: ['action', 'place'],
  additionalProperties: false,
});

/** The model's reply as { action, place }; anything malformed or half-finished means "none". */
export function readReply(content) {
  try {
    const { action, place } = JSON.parse(content.replace(/^\s*<think>[\s\S]*?<\/think>/, ''));
    if (!ACTIONS.includes(action)) return { action: 'none', place: 'none' };
    if (action !== 'go') return { action, place: 'none' };
    return Object.hasOwn(PLACES, place) ? { action, place } : { action: 'none', place: 'none' };
  } catch {
    return { action: 'none', place: 'none' };
  }
}

const AS_ACTION = { come_here: 'come_here', forward: 'move_forward', backward: 'move_backward' };

/** What the robot does with a reply: stop at once, ask before any movement, or nothing (null). */
export function suggestionOf({ action, place }, locs, negated = false) {
  if (action === 'stop') return { stop: true };
  if (negated) return null;                 // "don't go there" must not come back as "did you mean go there?"
  const option = action === 'go' ? locs.get(place)?.label : ACTION_TEXT[AS_ACTION[action]];
  if (!option) return null;
  return { question: `Did you mean: ${action === 'go' ? `go to the ${option}` : option}?`, options: [option, 'no'] };
}

/** Download (once; the browser keeps it) and start a model. `progress` gets (fraction 0..1, text). */
export async function loadModel(id, progress = () => {}) {
  const { CreateWebWorkerMLCEngine } = await import(WEBLLM);
  const worker = new Worker(new URL('./llm-worker.js', import.meta.url), { type: 'module' });   // keeps the page responsive
  let engine;
  try {
    engine = await CreateWebWorkerMLCEngine(worker, id, { initProgressCallback: (r) => progress(r.progress, r.text) });
  } catch (err) {
    worker.terminate();                     // otherwise every retry leaves one more behind, holding memory
    throw err;
  }
  return async function understand(text) {
    const out = await engine.chat.completions.create({
      messages: messages(text), temperature: 0, max_tokens: 40,
      response_format: { type: 'json_object', schema: SCHEMA }, extra_body: { enable_thinking: false },
    });
    return readReply(out.choices[0].message.content);
  };
}
