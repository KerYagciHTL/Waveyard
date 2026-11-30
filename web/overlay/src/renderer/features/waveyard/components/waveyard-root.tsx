import { WaveyardIOSMediaSession } from '/@/renderer/features/waveyard/components/ios-media-session';
import { WaveyardPasswordGate } from '/@/renderer/features/waveyard/components/password-gate';
import {
    isIOS,
    WaveyardPreferencesSync,
} from '/@/renderer/features/waveyard/components/preferences-sync';

const ios = isIOS();

/** Everything Waveyard mounts once for a logged-in session. */
export const WaveyardRoot = () => (
    <>
        <WaveyardPasswordGate />
        <WaveyardPreferencesSync />
        {ios && <WaveyardIOSMediaSession />}
    </>
);
