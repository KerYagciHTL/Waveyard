import { useQueryClient } from '@tanstack/react-query';
import { FormEvent, useState } from 'react';

import { api } from '/@/renderer/api';
import { useWaveyardMe, waveyardFetch } from '/@/renderer/features/waveyard/api';
import { useWaveyardText } from '/@/renderer/features/waveyard/i18n';
import { useAuthStore, useAuthStoreActions } from '/@/renderer/store';
import { Button } from '/@/shared/components/button/button';
import { Modal } from '/@/shared/components/modal/modal';
import { PasswordInput } from '/@/shared/components/password-input/password-input';
import { Stack } from '/@/shared/components/stack/stack';
import { Text } from '/@/shared/components/text/text';
import { toast } from '/@/shared/components/toast/toast';
import { ServerType } from '/@/shared/types/domain-types';

const noop = () => {};

/** Blocks the app with a non-dismissable dialog until the initial password was changed. */
export const WaveyardPasswordGate = () => {
    const { data } = useWaveyardMe();

    if (!data?.mustChangePassword) return null;

    return (
        <Modal
            closeOnClickOutside={false}
            closeOnEscape={false}
            handlers={{ close: noop, open: noop, toggle: noop }}
            opened
            size="sm"
            title={<PasswordGateTitle />}
            withCloseButton={false}
        >
            <PasswordForm />
        </Modal>
    );
};

const PasswordGateTitle = () => {
    const { dict } = useWaveyardText();
    return <>{dict.changePassword}</>;
};

const PasswordForm = () => {
    const { dict } = useWaveyardText();
    const queryClient = useQueryClient();
    const { setCurrentServer, updateServer } = useAuthStoreActions();
    const [current, setCurrent] = useState('');
    const [next, setNext] = useState('');
    const [confirm, setConfirm] = useState('');
    const [loading, setLoading] = useState(false);

    const tooShort = next.length > 0 && next.length < 8;
    const mismatch = confirm.length > 0 && confirm !== next;
    const canSubmit = current.length > 0 && next.length >= 8 && confirm === next;

    const handleSubmit = async (e: FormEvent) => {
        e.preventDefault();
        if (!canSubmit) return;
        setLoading(true);
        try {
            await waveyardFetch('/password', {
                body: JSON.stringify({ currentPassword: current, newPassword: next }),
                method: 'POST',
            });

            // The stored Subsonic credential is derived from the password, so log in again.
            const server = useAuthStore.getState().currentServer;
            if (server) {
                const auth = await api.controller.authenticate(
                    server.url,
                    { legacy: false, password: next, username: server.username },
                    server.type as ServerType,
                );
                if (auth) {
                    updateServer(server.id, {
                        credential: auth.credential,
                        ndCredential: auth.ndCredential,
                    });
                    const updated = useAuthStore.getState().actions.getServer(server.id);
                    if (updated) setCurrentServer(updated);
                }
            }

            toast.success({ message: dict.passwordChanged });
            await queryClient.invalidateQueries({ queryKey: ['waveyard'] });
        } catch (error) {
            const message = (error as Error).message;
            toast.error({
                message:
                    message === 'wrong_current_password' ? dict.wrongCurrentPassword : message,
            });
        } finally {
            setLoading(false);
        }
    };

    return (
        <form onSubmit={handleSubmit}>
            <Stack gap="md">
                <Text isMuted size="sm">
                    {dict.passwordRequired}
                </Text>
                <PasswordInput
                    autoComplete="current-password"
                    data-autofocus
                    label={dict.currentPassword}
                    onChange={(e) => setCurrent(e.currentTarget.value)}
                    required
                    value={current}
                />
                <PasswordInput
                    autoComplete="new-password"
                    error={tooShort ? dict.passwordTooShort : undefined}
                    label={dict.newPassword}
                    onChange={(e) => setNext(e.currentTarget.value)}
                    required
                    value={next}
                />
                <PasswordInput
                    autoComplete="new-password"
                    error={mismatch ? dict.passwordMismatch : undefined}
                    label={dict.confirmPassword}
                    onChange={(e) => setConfirm(e.currentTarget.value)}
                    required
                    value={confirm}
                />
                <Button disabled={!canSubmit} loading={loading} type="submit" variant="filled">
                    {dict.changePassword}
                </Button>
            </Stack>
        </form>
    );
};
