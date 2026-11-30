import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { useAuth } from './auth/AuthContext';
import { LoginPage } from './auth/LoginPage';
import { RoleSwitchPage } from './auth/RoleSwitchPage';
import { PatientApp } from './patient/PatientApp';
import { Shell } from './shell/Shell';
import { ErrorNote, Skeleton } from './ui/kit';
import { Toasts } from './ui/toast';

/* Yoʻllar: /login va /s/<boʻlim kodi>. Manzil «#» bilan yuritiladi: server statik fayllarni beradi va
   ichki yoʻllar uchun index.html qaytarmaydi, shuning uchun sahifa yangilanganda ham manzil ishlashi kerak. */
export function App() {
  const { state, refresh } = useAuth();
  const { pathname } = useLocation();

  // Bemor kabineti — alohida mobil sahifa: oʻz kirishi, xodim qobigʻisiz.
  if (pathname === '/m' || pathname.startsWith('/m/')) return <Toasts key="m"><PatientApp /></Toasts>;
  if (state.phase === 'loading') return <div className="page"><Skeleton rows={4} /></div>;
  if (state.phase === 'error') return <div className="page"><ErrorNote error={state.error} retry={() => void refresh()} /></div>;
  if (state.phase !== 'ready') return pathname === '/login' ? <LoginPage /> : <Navigate to="/login" replace />;
  if (pathname === '/login') return <Navigate to="/" replace />;
  if (pathname === '/roles') return <Toasts key={state.me.account.id}><RoleSwitchPage me={state.me} /></Toasts>;
  // Xabarlar xodimga bogʻlangan: boshqa xodim kirsa, oldingisining xabarlari koʻrinmaydi.
  return (
    <Toasts key={state.me.account.id}>
      {state.expired && <LoginPage />}
      {/* Sessiya tugaganda ish maydoni yashiriladi, lekin xotirada qoladi: kiritilgan narsa yoʻqolmaydi. */}
      <div className="app-root" hidden={state.expired}>
        <Routes>
          <Route path="/s/:code/:id" element={<Shell key={state.me.account.id} me={state.me} />} />
          <Route path="/s/:code" element={<Shell key={state.me.account.id} me={state.me} />} />
          <Route path="*" element={<Shell key={state.me.account.id} me={state.me} />} />
        </Routes>
      </div>
    </Toasts>
  );
}
