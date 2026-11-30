import { Link } from 'react-router';

import styles from './waveyard.module.css';

import { SidebarItem } from '/@/renderer/features/sidebar/components/sidebar-item';
import { StorageMeter } from '/@/renderer/features/waveyard/components/storage-meter';
import { useWaveyardText } from '/@/renderer/features/waveyard/i18n';
import { AppRoute } from '/@/renderer/router/routes';
import { Group } from '/@/shared/components/group/group';
import { Icon } from '/@/shared/components/icon/icon';

/** "Import" entry plus the storage bar, pinned to the bottom of the sidebar. */
export const WaveyardSidebarSection = () => {
    const { dict } = useWaveyardText();

    return (
        <div className={styles.sidebarSection}>
            <SidebarItem to={AppRoute.WAVEYARD_IMPORT}>
                <Group gap="md">
                    <Icon icon="download" size="lg" />
                    {dict.importNav}
                </Group>
            </SidebarItem>
            <Link className={styles.meterLink} to={AppRoute.WAVEYARD_IMPORT}>
                <StorageMeter />
            </Link>
        </div>
    );
};
