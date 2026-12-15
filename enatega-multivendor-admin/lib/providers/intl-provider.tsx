'use client';

import { NextIntlClientProvider } from 'next-intl';
import React from 'react';

interface AdminIntlProviderProps {
  children: React.ReactNode;
  locale: string;
  messages: Record<string, string>;
}

export default function AdminIntlProvider({
  children,
  locale,
  messages,
}: AdminIntlProviderProps) {
  // Normaliza las llaves quitando puntos para evitar INVALID_KEY
  const sanitizedMessages = React.useMemo(() => {
    const clean: Record<string, string> = {};
    if (messages) {
      Object.entries(messages).forEach(([key, value]) => {
        const safeKey = key.replace(/\./g, '_');
        clean[safeKey] = value;
      });
    }
    return clean;
  }, [messages]);

  return (
    <NextIntlClientProvider
      locale={locale}
      messages={sanitizedMessages}
      onError={(error) => {
        // Evita que errores de traducción faltante rompan la UI
        if (error.code === 'MISSING_MESSAGE') return;
        console.warn(error);
      }}
      getMessageFallback={({ key }) => key.replace(/_/g, '.')}
    >
      {children}
    </NextIntlClientProvider>
  );
}
