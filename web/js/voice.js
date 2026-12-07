// Optional voice input through the browser's own speech recognition (Chrome, Edge, Safari).
// Hidden where unsupported. Note: some browsers send the audio to their vendor's servers.
// How well quiet, loud, noisy or accented speech is heard is up to that recogniser.
export function attachVoice(button, { language, interim, final, error }) {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) return false;
  button.hidden = false;
  let rec = null;
  button.addEventListener('click', () => {
    if (rec) { rec.stop(); return; }
    rec = new SR();
    rec.lang = language();
    rec.interimResults = true;
    rec.maxAlternatives = 5;
    rec.onresult = (e) => {
      const r = e.results[e.results.length - 1];
      if (r.isFinal) final(Array.from(r, (a) => ({ transcript: a.transcript, confidence: a.confidence || 0 })));
      else interim(r[0].transcript);
    };
    const unheard = "Didn't catch that. Come closer or speak a little louder, check the language above, and try again.";
    rec.onnomatch = () => error(unheard);
    rec.onerror = (e) => e.error !== 'aborted' && error({
      'not-allowed': 'Microphone access is blocked. Allow it in the address bar, or type the instruction instead.',
      'service-not-allowed': "This browser doesn't offer speech recognition here. Try Chrome, Edge or Safari, or type instead.",
      network: "This browser's speech recognition service isn't reachable (Brave and some others turn it off). Try Chrome, Edge or Safari, or type instead.",
      'audio-capture': 'No microphone was found. Connect one, or type the instruction instead.',
      'language-not-supported': "This browser can't recognise that language. Pick another, or type instead.",
      'no-speech': unheard,
    }[e.error] || `Speech recognition stopped (${e.error}).`);
    rec.onend = () => { rec = null; button.setAttribute('aria-pressed', 'false'); };
    button.setAttribute('aria-pressed', 'true');
    rec.start();
  });
  return true;
}
