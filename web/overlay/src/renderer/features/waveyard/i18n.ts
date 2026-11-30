import { useTranslation } from 'react-i18next';

const en = {
    changePassword: 'Change password',
    confirmPassword: 'Repeat new password',
    currentPassword: 'Current password',
    delete: 'Delete',
    deleteConfirm:
        'Delete this import, its playlist and the downloaded songs that no other playlist uses?',
    deleted: 'Import deleted',
    importButton: 'Import',
    importHint:
        'Paste a Spotify playlist, album or track link, or a YouTube / YouTube Music video or playlist link.',
    importNav: 'Import',
    importStarted: 'Import started',
    importTitle: 'Import music',
    lastSynced: 'Last updated',
    newPassword: 'New password (min. 8 characters)',
    noImports: 'No imports yet. Paste a link above to get started.',
    passwordChanged: 'Password changed',
    passwordMismatch: 'The passwords do not match',
    passwordRequired: 'Please choose your own password before you continue.',
    passwordTooShort: 'At least 8 characters',
    refresh: 'Refresh',
    refreshHint: 'Fetch new songs from the original playlist',
    refreshStarted: 'Refreshing playlist...',
    status: {
        done: 'Done',
        downloading: 'Downloading',
        failed: 'Failed',
        partial: 'Done (some songs not found)',
        queued: 'Waiting',
        quota: 'Storage full',
        resolving: 'Reading playlist',
    },
    storage: 'Storage',
    storageFull: 'Storage is full. Delete an import to make room.',
    storageUsed: '{{used}} of {{limit}} used',
    tracks: '{{done}} / {{total}} songs',
    tracksFailed: '{{failed}} not found',
    urlPlaceholder: 'https://open.spotify.com/playlist/...',
    wrongCurrentPassword: 'The current password is wrong',
};

type Dict = typeof en;

const de: Dict = {
    changePassword: 'Passwort ändern',
    confirmPassword: 'Neues Passwort wiederholen',
    currentPassword: 'Aktuelles Passwort',
    delete: 'Löschen',
    deleteConfirm:
        'Diesen Import, die Playlist und alle heruntergeladenen Songs löschen, die in keiner anderen Playlist vorkommen?',
    deleted: 'Import gelöscht',
    importButton: 'Importieren',
    importHint:
        'Füge einen Link zu einer Spotify-Playlist, einem Album oder Song ein, oder einen YouTube- / YouTube-Music-Link zu einem Video oder einer Playlist.',
    importNav: 'Importieren',
    importStarted: 'Import gestartet',
    importTitle: 'Musik importieren',
    lastSynced: 'Zuletzt aktualisiert',
    newPassword: 'Neues Passwort (mind. 8 Zeichen)',
    noImports: 'Noch keine Importe. Füge oben einen Link ein, um loszulegen.',
    passwordChanged: 'Passwort geändert',
    passwordMismatch: 'Die Passwörter stimmen nicht überein',
    passwordRequired: 'Bitte wähle zuerst ein eigenes Passwort, bevor es weitergeht.',
    passwordTooShort: 'Mindestens 8 Zeichen',
    refresh: 'Aktualisieren',
    refreshHint: 'Neue Songs aus der Original-Playlist holen',
    refreshStarted: 'Playlist wird aktualisiert...',
    status: {
        done: 'Fertig',
        downloading: 'Lädt herunter',
        failed: 'Fehlgeschlagen',
        partial: 'Fertig (einige Songs nicht gefunden)',
        queued: 'Wartet',
        quota: 'Speicher voll',
        resolving: 'Liest Playlist',
    },
    storage: 'Speicher',
    storageFull: 'Der Speicher ist voll. Lösche einen Import, um Platz zu schaffen.',
    storageUsed: '{{used}} von {{limit}} belegt',
    tracks: '{{done}} / {{total}} Songs',
    tracksFailed: '{{failed}} nicht gefunden',
    urlPlaceholder: 'https://open.spotify.com/playlist/...',
    wrongCurrentPassword: 'Das aktuelle Passwort ist falsch',
};

const format = (text: string, vars?: Record<string, number | string>) =>
    vars ? text.replace(/\{\{(\w+)\}\}/g, (_, key) => String(vars[key] ?? '')) : text;

export const useWaveyardText = () => {
    const { i18n } = useTranslation();
    const dict = i18n.language?.toLowerCase().startsWith('de') ? de : en;
    return { dict, format };
};
