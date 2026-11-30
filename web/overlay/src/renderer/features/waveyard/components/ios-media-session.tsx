import { useEffect } from 'react';

/**
 * iOS ties the lock screen / home screen "Now Playing" state to the audio element that is
 * currently playing. The player alternates between two <audio> elements, so after a track change
 * the previous element pauses and iOS shows "paused" although music is playing. This keeps the
 * Media Session state and position in line with whichever element is actually audible.
 */
export const WaveyardIOSMediaSession = () => {
    useEffect(() => {
        const session = navigator.mediaSession;
        if (!session) return undefined;

        const playingElement = () =>
            Array.from(document.querySelectorAll('audio')).find(
                (el) => !el.paused && !el.ended && el.readyState > 2,
            );

        const sync = () => {
            const el = playingElement();
            session.playbackState = el ? 'playing' : 'paused';
            if (el && Number.isFinite(el.duration) && el.duration > 0) {
                try {
                    session.setPositionState({
                        duration: el.duration,
                        playbackRate: el.playbackRate || 1,
                        position: Math.min(el.currentTime, el.duration),
                    });
                } catch {
                    // setPositionState throws on inconsistent values; the next event fixes it.
                }
            }
        };

        // Media events do not bubble, but they do pass the capture phase on document.
        const events = ['playing', 'pause', 'ended', 'seeked', 'durationchange', 'ratechange'];
        let pending: ReturnType<typeof setTimeout> | undefined;
        const schedule = () => {
            clearTimeout(pending);
            // Let a gapless hand-over finish before deciding between "playing" and "paused".
            pending = setTimeout(sync, 250);
        };
        events.forEach((name) => document.addEventListener(name, schedule, true));
        const interval = setInterval(sync, 15_000);

        return () => {
            clearTimeout(pending);
            clearInterval(interval);
            events.forEach((name) => document.removeEventListener(name, schedule, true));
        };
    }, []);

    return null;
};
