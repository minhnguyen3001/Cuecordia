// Example sentences per language for the page. Tests check that each one is understood.
export const EXAMPLES = {
  en: { go: ['Go to the kitchen', 'Go to the nearest table', 'Go over there', 'Come here'], stop: 'stop', note: '' },
  vi: { go: ['Đi đến nhà bếp', 'Đi đến cái bàn gần nhất', 'Đi đến đằng kia', 'Lại đây'], stop: 'dừng lại' },
  zh: { go: ['去厨房', '去最近的桌子', '去那边', '过来'], stop: '停下' },
  es: { go: ['Ve a la cocina', 'Ve a la mesa más cercana', 'Ve allí', 'Ven aquí'], stop: 'detente' },
  fr: { go: ['Va à la cuisine', 'Va à la table la plus proche', 'Va là-bas', 'Viens ici'], stop: 'arrête' },
  hi: { go: ['रसोई में जाओ', 'सबसे पास वाली मेज़ पर जाओ', 'उधर जाओ', 'यहाँ आओ'], stop: 'रुको' },
};

export const languageNote = (lang) => (lang === 'en' ? ''
  : `To stop, say “${EXAMPLES[lang].stop}” or “stop”. The robot answers in English. These word lists have not been checked by native speakers.`);

/**
 * Which of the recogniser's guesses to believe. An accent often puts the right words second, so if the best guess
 * is not a command, take the next one that is, with less confidence. Never skip past a "don't", a question or a "later".
 */
export function chooseAlternative(guesses, read, blocks) {
  const [top] = guesses;
  if (read(top.transcript).action !== 'unknown' || guesses.some((g) => blocks(g.transcript))) return top;
  const other = guesses.find((g) => read(g.transcript).action !== 'unknown');
  return other ? { transcript: other.transcript, confidence: (top.confidence || 0.8) * 0.8 } : top;
}
