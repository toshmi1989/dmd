import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { HashRouter } from 'react-router-dom';
// Dizayn-tizim: yagona manba — ../design (nusxa koʻchirilmaydi). Qoʻshimcha qoidalar — styles/app.css, faqat tokenlarda.
import '../../design/tokens/tokens.css';
import '../../design/css/components.css';
import '../../design/css/screens.css';
import './styles/app.css';
import { App } from './App';
import { AuthProvider } from './auth/AuthContext';
import { ApiError } from './lib/api';

/* Kabinet /m manzilidan ochildi (Telegram tugmasi): Telegram oʻz maʼlumotini (#tgWebAppData=…) hashga qoʻyadi, ilova esa hash-marshrutda.
   Maʼlumot saqlanadi (PatientApp oʻqiydi), manzil #/m ga oʻtkaziladi. */
if (window.location.pathname === '/m' || window.location.pathname.startsWith('/m/')) {
  if (/tgWebAppData=/.test(window.location.hash)) (window as unknown as { __tgHash?: string }).__tgHash = window.location.hash;
  window.history.replaceState(null, '', `/${window.location.search}#${window.location.pathname}`);
} else if (/tgWebAppData=/.test(window.location.hash)) {
  (window as unknown as { __tgHash?: string }).__tgHash = window.location.hash;
  window.history.replaceState(null, '', `${window.location.pathname}${window.location.search}#/m`);
}

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // 401/403/404 qayta urinish bilan tuzalmaydi; tarmoq xatosida bir marta qayta uriniladi.
      retry: (count, error) => !(error instanceof ApiError && error.status >= 400 && error.status < 500) && count < 1,
      refetchOnWindowFocus: false,
      staleTime: 0,
    },
  },
});

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <HashRouter>
        <AuthProvider>
          <App />
        </AuthProvider>
      </HashRouter>
    </QueryClientProvider>
  </StrictMode>,
);
