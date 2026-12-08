// Example sentences per language for the page. Tests check that each one is understood.
export const EXAMPLES = {
  en: { go: ['Go to the kitchen', 'Go to the nearest table', 'Go over there', 'Come here'], stop: 'stop', note: '' },
  vi: { go: ['Đi đến nhà bếp', 'Đi đến cái bàn gần nhất', 'Đi đến đằng kia', 'Lại đây'], stop: 'dừng lại' },
  zh: { go: ['去厨房', '去最近的桌子', '去那边', '过来'], stop: '停下' },
  es: { go: ['Ve a la cocina', 'Ve a la mesa más cercana', 'Ve allí', 'Ven aquí'], stop: 'detente' },
  fr: { go: ['Va à la cuisine', 'Va à la table la plus proche', 'Va là-bas', 'Viens ici'], stop: 'arrête' },
  hi: { go: ['रसोई में जाओ', 'सबसे पास वाली मेज़ पर जाओ', 'उधर जाओ', 'यहाँ आओ'], stop: 'रुको' },
  ja: { go: ['台所に行って', '一番近いテーブルに行って', 'あそこに行って', 'こっちに来て'], stop: '止まって' },
  ko: { go: ['부엌으로 가', '가장 가까운 테이블로 가', '저기로 가', '이리 와'], stop: '멈춰' },
  ru: { go: ['Иди на кухню', 'Иди к ближайшему столу', 'Иди туда', 'Иди сюда'], stop: 'стой' },
};

export const languageNote = (lang) => (lang === 'en' ? ''
  : `To stop, say “${EXAMPLES[lang].stop}” or “stop”. The robot answers in English. These word lists have not been checked by native speakers.`);

/**
 * No longer than the example commands. The word lists take any place name in a sentence as a wish to go there
 * ("we ate in the kitchen yesterday"), so with the language model loaded, longer sentences are the model's to read.
 */
export const isPlain = (text) => (/[\u3040-\u30ff\u4e00-\u9fff]/.test(text)
  // Chinese and Japanese do not space words; Japanese kana spell out endings, so its sentences run longer
  ? text.replace(/[^\p{L}]/gu, '').length <= (/[\u3040-\u30ff]/.test(text) ? 12 : 8)
  : text.trim().split(/\s+/).length <= 7);

// the same words as cuecordia_ai/dialogue.py, English only like the robot's questions
const YES = new Set(['yes', 'yeah', 'yep', 'yup', 'ok', 'okay', 'sure', 'correct']);
const NO = new Set(['no', 'nope', 'nah', 'cancel', 'nothing', 'neither', 'never']);
const FILLER = new Set(['please', 'thanks', 'thank', 'you', 'go', 'ahead', 'do', 'it', "that's", "it's", 'is', 'that', 'fine']);

const wordsOf = (text) => text.toLowerCase().replace(/’/g, "'").split(/[^\p{L}']+/u).filter(Boolean);

/** A "no", possibly not typed to the end yet ("n", "no th"): not a reason to take the question away. */
export function couldBeNo(text) {
  const words = wordsOf(text);
  if (!words.length) return false;
  const last = words.pop();
  if (!words.length) return [...NO].some((w) => w.startsWith(last));
  return words.some((w) => NO.has(w)) && words.every((w) => NO.has(w) || FILLER.has(w))
    && [...NO, ...FILLER].some((w) => w.startsWith(last));
}

/** true or false when the whole text is a yes or a no; null when it says anything else. */
export function yesNo(text) {
  const words = wordsOf(text);
  const only = (set) => words.every((w) => set.has(w) || FILLER.has(w));
  if (words.some((w) => NO.has(w))) return only(NO) ? false : null;
  const agrees = words.some((w) => YES.has(w)) || (words.includes('go') && words.includes('ahead'));
  return agrees && only(YES) ? true : null;
}

/**
 * Which of the recogniser's guesses to believe. An accent often puts the right words second, so if the best guess
 * is not a command, take the next one that is, with less confidence. Never skip past a "don't", a question or a "later".
 */
export function chooseAlternative(guesses, read, blocks) {
  const [top] = guesses;
  const lessSure = (g) => ({ transcript: g.transcript, confidence: (top.confidence || 0.8) * 0.8 });
  const yes = yesNo(top.transcript);
  if (yes !== null) {
    // never confirm past a possible "stop", nor a "yes" past a possible "nah" or "don't"
    const against = guesses.find((g) => read(g.transcript).action === 'stop')
      || (yes && guesses.find((g) => yesNo(g.transcript) === false || blocks(g.transcript)));
    return against ? lessSure(against) : top;
  }
  if (read(top.transcript).action !== 'unknown' || guesses.some((g) => blocks(g.transcript))) return top;
  const other = guesses.find((g) => read(g.transcript).action !== 'unknown');
  return other ? lessSure(other) : top;
}
