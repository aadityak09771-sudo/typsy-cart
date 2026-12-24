import { createAudioPlayer } from 'expo-audio';

let lastCartSoundAt = 0;
let cachedPlayer: ReturnType<typeof createAudioPlayer> | null = null;

function getCartSoundPlayer() {
  if (!cachedPlayer) {
    cachedPlayer = createAudioPlayer(require('@/assets/sounds/cart-add.wav'));
  }
  return cachedPlayer;
}

/**
 * Play the crisp 1318.5 Hz TipsyCart Add-to-Cart click chime (250 ms cooldown),
 * matching the website's `window.TipsyCartSound.play("cart_add")` behavior.
 */
export function playCartAddSound(): void {
  const now = Date.now();
  if (now - lastCartSoundAt < 250) {
    return;
  }
  lastCartSoundAt = now;

  try {
    const player = getCartSoundPlayer();
    void player.seekTo(0).then(() => {
      player.play();
    });
  } catch {
    // Ignore audio errors on unsupported devices or muted environments
  }
}
