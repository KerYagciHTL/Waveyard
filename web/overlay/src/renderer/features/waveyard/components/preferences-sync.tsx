import { useEffect } from 'react';
import { shallow } from 'zustand/shallow';

import { waveyardFetch } from '/@/renderer/features/waveyard/api';
import { usePlayerStoreBase } from '/@/renderer/store/player.store';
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

const applyRemote = (remote: Partial<Playback>) => {
    const state = usePlayerStoreBase.getState();
    if (Object.values(PlayerStyle).includes(remote.transitionType as PlayerStyle)) {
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
                } else {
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
                if (!ready || applying) return;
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
