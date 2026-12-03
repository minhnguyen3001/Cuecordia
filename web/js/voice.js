// Optional voice input through the browser's own speech recognition (Chrome, Edge, Safari).
// Hidden where unsupported. Note: some browsers send the audio to their vendor's servers.
export function attachVoice(button, { interim, final, error }) {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) return false;
  button.hidden = false;
  let rec = null;
  button.addEventListener('click', () => {
    if (rec) { rec.stop(); return; }
    rec = new SR();
    rec.lang = 'en-US';
    rec.interimResults = true;
    rec.maxAlternatives = 1;
    rec.onresult = (e) => {
      const r = e.results[e.results.length - 1];
      if (r.isFinal) final(r[0].transcript, r[0].confidence || 0);
      else interim(r[0].transcript);
    };
    rec.onerror = (e) => error(e.error === 'not-allowed' || e.error === 'service-not-allowed'
      ? 'Microphone access is blocked here. Type the instruction instead, or open this page in its own tab.'
      : e.error === 'no-speech' ? "Didn't hear anything. Try again, or type instead." : `Speech recognition stopped (${e.error}).`);
    rec.onend = () => { rec = null; button.setAttribute('aria-pressed', 'false'); };
    button.setAttribute('aria-pressed', 'true');
    rec.start();
  });
  return true;
}
