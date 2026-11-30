import { WaveyardPasswordGate } from '/@/renderer/features/waveyard/components/password-gate';
import { WaveyardPreferencesSync } from '/@/renderer/features/waveyard/components/preferences-sync';

/** Everything Waveyard mounts once for a logged-in session. */
export const WaveyardRoot = () => (
    <>
        <WaveyardPasswordGate />
        <WaveyardPreferencesSync />
    </>
);
