// Optional webcam input: MediaPipe hand and face landmarks, loaded on demand from a CDN.
// The robot's logic gets landmarks in UNMIRRORED image coordinates with x and z scaled by the
// aspect ratio so all three axes share one unit, matching cuecordia_ai.gesture / cuecordia_ai.head_pose.
const VERSION = '0.10.14';
const BASE = `https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@${VERSION}`;
const HAND_MODEL = 'https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task';
const FACE_MODEL = 'https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task';
const FACE_POINTS = { left_eye: 263, right_eye: 33, nose: 1, mouth_left: 291, mouth_right: 61 };
const FRAME_MS = 66;   // ~15 fps is plenty for gestures and keeps laptops cool

async function create(Task, fileset, model, extra) {
  const opts = (delegate) => ({ baseOptions: { modelAssetPath: model, delegate }, runningMode: 'VIDEO', ...extra });
  try { return await Task.createFromOptions(fileset, opts('GPU')); }
  catch { return Task.createFromOptions(fileset, opts('CPU')); }
}

export async function startCamera(video, onFrame) {
  const stream = await navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480, facingMode: 'user' }, audio: false });
  try {
    video.srcObject = stream;
    video.hidden = false;
    await video.play();
    const vision = await import(`${BASE}/vision_bundle.mjs`);
    const fileset = await vision.FilesetResolver.forVisionTasks(`${BASE}/wasm`);
    const [hands, faces] = await Promise.all([
      create(vision.HandLandmarker, fileset, HAND_MODEL, { numHands: 1 }),
      create(vision.FaceLandmarker, fileset, FACE_MODEL, { numFaces: 1 }),
    ]);
    let running = true, last = -Infinity;
    const tick = () => {
      if (!running) return;
      const t = performance.now();
      if (video.readyState >= 2 && t - last >= FRAME_MS) {
        last = t;
        const aspect = video.videoWidth / video.videoHeight;
        const h = hands.detectForVideo(video, t);
        const f = faces.detectForVideo(video, t);
        const hand = h.landmarks && h.landmarks[0] ? h.landmarks[0].map((p) => [p.x * aspect, p.y, p.z * aspect]) : null;
        const handScore = h.handedness && h.handedness[0] ? h.handedness[0][0].score : 0;
        const fl = f.faceLandmarks && f.faceLandmarks[0];
        const face = fl ? Object.fromEntries(Object.entries(FACE_POINTS).map(([k, i]) => [k, [fl[i].x * aspect, fl[i].y]])) : null;
        onFrame({ hand, handScore, face });
      }
      requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
    return () => {
      running = false;
      stream.getTracks().forEach((tr) => tr.stop());
      hands.close(); faces.close();
      video.hidden = true;
    };
  } catch (err) {
    stream.getTracks().forEach((tr) => tr.stop());
    video.hidden = true;
    throw err;
  }
}
