import { useEffect } from 'react';
import { shallow } from 'zustand/shallow';

import { waveyardFetch } from '/@/renderer/features/waveyard/api';
import { usePlayerStoreBase } from '/@/renderer/store/player.store';
import { useSettingsStore } from '/@/renderer/store/settings.store';
import { CrossfadeStyle, PlayerStyle } from '/@/shared/types/types';

type Playback = {
    crossfadeDuration: number;
    crossfadeStyle: CrossfadeStyle;
    transitionType: PlayerStyle;
};

const pick = (player: Playback): Playback => ({
    crossfadeDuration: player.crossfadeDuration,
    crossfadeStyle: player.crossfadeStyle,
    transitionType: player.transitionType,
});

/** iPhone / iPad (iPadOS reports itself as a Mac, so also check for touch). */
export const isIOS = () =>
    /iPad|iPhone|iPod/.test(navigator.userAgent) ||
    (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);

/**
 * iOS suspends Web Audio as soon as the screen locks, so routing playback through it means
 * silence on the lock screen. Plain <audio> keeps playing in the background, but iOS does not
 * let web pages change its volume, so a crossfade is impossible there: use gapless instead.
 * Returns true when the page has to reload for the audio engine change to take effect.
 */
const prepareIOSPlayback = () => {
    const audioSession = (navigator as Navigator & { audioSession?: { type: string } })
        .audioSession;
    if (audioSession) audioSession.type = 'playback';

    const player = usePlayerStoreBase.getState();
    if (player.player.transitionType !== PlayerStyle.GAPLESS) {
        player.setTransitionType(PlayerStyle.GAPLESS);
    }

    const settings = useSettingsStore.getState();
    if (settings.playback.webAudio) {
        settings.actions.setSettings({ playback: { webAudio: false } });
        return true;
    }
    return false;
};

const applyRemote = (remote: Partial<Playback>) => {
    const state = usePlayerStoreBase.getState();
    if (!isIOS() && Object.values(PlayerStyle).includes(remote.transitionType as PlayerStyle)) {
        state.setTransitionType(remote.transitionType as PlayerStyle);
    }
    if (Object.values(CrossfadeStyle).includes(remote.crossfadeStyle as CrossfadeStyle)) {
        state.setCrossfadeStyle(remote.crossfadeStyle as CrossfadeStyle);
    }
    if (typeof remote.crossfadeDuration === 'number') {
        state.setCrossfadeDuration(remote.crossfadeDuration);
    }
};

/**
 * Keeps the crossfade settings in sync across devices: the server copy is applied when the app
 * starts or comes back to the foreground, and local changes are saved back to the server.
 */
export const WaveyardPreferencesSync = () => {
    const hydrated = usePlayerStoreBase((state) => state.hydrated);

    useEffect(() => {
        if (!hydrated) return undefined;

        const ios = isIOS();
        if (ios && prepareIOSPlayback()) {
            // The audio engine is created at startup; give the settings store a moment to persist.
            setTimeout(() => window.location.reload(), 300);
            return undefined;
        }

        let ready = false;
        let applying = false;
        let saveTimer: ReturnType<typeof setTimeout> | undefined;

        const save = (playback: Playback) =>
            waveyardFetch('/preferences', {
                body: JSON.stringify({ playback }),
                method: 'PUT',
            }).catch(() => {});

        const pull = async () => {
            try {
                const data = await waveyardFetch<{ playback: null | Partial<Playback> }>(
                    '/preferences',
                );
                if (data.playback) {
                    applying = true;
                    applyRemote(data.playback);
                    applying = false;
                } else if (!ios) {
                    // First device: seed the server with this device's settings.
                    await save(pick(usePlayerStoreBase.getState().player as Playback));
                }
            } catch {
                // Offline or not logged in yet: keep local settings.
            }
            ready = true;
        };

        const unsubscribe = usePlayerStoreBase.subscribe(
            (state) => pick(state.player as Playback),
            (playback) => {
                // iOS runs its own forced settings and must not overwrite the other devices.
                if (!ready || applying || ios) return;
                clearTimeout(saveTimer);
                saveTimer = setTimeout(() => save(playback), 800);
            },
            { equalityFn: shallow },
        );

        const onVisible = () => {
            if (document.visibilityState === 'visible') pull();
        };

        pull();
        document.addEventListener('visibilitychange', onVisible);

        return () => {
            unsubscribe();
            clearTimeout(saveTimer);
            document.removeEventListener('visibilitychange', onVisible);
        };
    }, [hydrated]);

    return null;
};
