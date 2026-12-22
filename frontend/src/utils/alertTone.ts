// A short two-note tone for the Tag Board, made with Web Audio so there is no sound file to load.
// Browsers start an audio context suspended until the person has clicked or pressed a key on the page
// (https://developer.mozilla.org/en-US/docs/Web/API/Web_Audio_API/Best_practices#autoplay_policy),
// so readyAlertTone resumes it on the first one.
let context: AudioContext | undefined;

function audio() {
  if (!context && typeof AudioContext !== 'undefined') context = new AudioContext();
  return context;
}

/** Get ready to play. Returns the cleanup for an effect. */
export function readyAlertTone() {
  const resume = () => {
    const ready = audio();
    if (ready?.state === 'suspended') void ready.resume().catch(() => undefined);
  };
  window.addEventListener('pointerdown', resume);
  window.addEventListener('keydown', resume);
  return () => {
    window.removeEventListener('pointerdown', resume);
    window.removeEventListener('keydown', resume);
  };
}

export function playAlertTone() {
  const ready = audio();
  if (!ready) return;
  const play = () => [660, 880].forEach((frequency, index) => {
    const start = ready.currentTime + index * 0.22;
    const tone = ready.createOscillator();
    const volume = ready.createGain();
    tone.frequency.value = frequency;
    // Fade in and out so neither note clicks.
    volume.gain.setValueAtTime(0, start);
    volume.gain.linearRampToValueAtTime(0.25, start + 0.02);
    volume.gain.linearRampToValueAtTime(0, start + 0.2);
    tone.connect(volume).connect(ready.destination);
    tone.start(start);
    tone.stop(start + 0.2);
  });
  if (ready.state === 'running') {
    play();
    return;
  }
  // On a page nobody has touched this waits for the first click. A tone that late would mean nothing,
  // so it is dropped; the page still lists who is overdue.
  const asked = Date.now();
  void ready.resume().then(() => { if (Date.now() - asked < 2000) play(); }).catch(() => undefined);
}
