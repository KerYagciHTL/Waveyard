import { Link } from 'react-router';

import styles from './waveyard.module.css';

import { SidebarItem } from '/@/renderer/features/sidebar/components/sidebar-item';
import { useWaveyardMe } from '/@/renderer/features/waveyard/api';
import { StorageMeter } from '/@/renderer/features/waveyard/components/storage-meter';
import { useWaveyardText } from '/@/renderer/features/waveyard/i18n';
import { AppRoute } from '/@/renderer/router/routes';
import { Group } from '/@/shared/components/group/group';
import { Icon } from '/@/shared/components/icon/icon';

/** "Import" (and for the admin "Users") entry plus the storage bar, pinned to the bottom of the sidebar. */
export const WaveyardSidebarSection = () => {
    const { dict } = useWaveyardText();
    const { data: me } = useWaveyardMe();

    return (
        <div className={styles.sidebarSection}>
            <SidebarItem to={AppRoute.WAVEYARD_IMPORT}>
                <Group gap="md">
                    <Icon icon="download" size="lg" />
                    {dict.importNav}
                </Group>
            </SidebarItem>
            {me?.role === 'admin' && (
                <SidebarItem to={AppRoute.WAVEYARD_USERS}>
                    <Group gap="md">
                        <Icon icon="userManage" size="lg" />
                        {dict.usersNav}
                    </Group>
                </SidebarItem>
            )}
            <Link className={styles.meterLink} to={AppRoute.WAVEYARD_IMPORT}>
                <StorageMeter />
            </Link>
        </div>
    );
};
