import { useNavigate } from 'react-router-dom';
import { t } from '../i18n';
import type { Me } from '../lib/types';
import { Icon } from '../ui/Icon';
import { Btn } from '../ui/kit';
import { RoleList, RolePickerSkeleton, useRolePicker } from './RolePicker';

/* Ish paytida rolni almashtirish (sinov rejimi): tanlangan rol bilan sessiya almashadi, ish joyi qayta ochiladi. */
export function RoleSwitchPage({ me }: { me: Me }) {
  const navigate = useNavigate();
  const picker = useRolePicker();
  return (
    <div className="shell shell--plain">
      <main className="main">
        <div className="page auth auth--wide screen-enter">
          <div className="brand"><span className="brand__mark"><Icon name="heart" /></span><span>{t('app.name')}</span></div>
          <div className="card stack stack--loose">
            <div className="stack stack--tight"><h1>{t('roles.title')}</h1><p className="muted">{t('roles.current', { name: me.account.display_name })}</p></div>
            {picker.isPending ? <RolePickerSkeleton /> : picker.data ? <RoleList items={picker.data} currentAccount={me.account.id} onPicked={() => navigate('/')} /> : <p className="muted">{t('roles.off')}</p>}
            <Btn level="text" id="roles-back" onClick={() => navigate('/')}>{t('roles.back')}</Btn>
          </div>
        </div>
      </main>
    </div>
  );
}
