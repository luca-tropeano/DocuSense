"use client";

import { useEffect, useState } from "react";
import { Github, KeyRound } from "lucide-react";
import { api } from "@/lib/api";
import type { OAuthProvider } from "@/lib/types";

function ProviderIcon({ id }: { id: string }) {
  if (id === "google") {
    return (
      <span className="flex h-5 w-5 items-center justify-center rounded-full bg-white text-sm font-bold text-[#4285F4] ring-1 ring-slate-200">
        G
      </span>
    );
  }
  if (id === "github") return <Github size={19} className="text-slate-800" />;
  return <KeyRound size={18} className="text-brand-600" />;
}

export default function SsoButtons({
  prefix = "Continua con",
}: {
  prefix?: string;
}) {
  const [providers, setProviders] = useState<OAuthProvider[]>([]);

  useEffect(() => {
    let active = true;
    api.auth
      .oauthProviders()
      .then((items) => {
        if (active) setProviders(items.filter((item) => item.enabled));
      })
      .catch(() => {
        // SSO non configurato: i pulsanti restano nascosti.
      });
    return () => {
      active = false;
    };
  }, []);

  if (providers.length === 0) return null;

  return (
    <div className="mt-6">
      <div className="relative">
        <div className="absolute inset-0 flex items-center" aria-hidden="true">
          <span className="w-full border-t border-slate-200" />
        </div>
        <div className="relative flex justify-center text-xs uppercase">
          <span className="bg-slate-50 px-3 text-slate-400">accesso aziendale</span>
        </div>
      </div>
      <div className="mt-4 grid gap-2">
        {providers.map((provider) => (
          <a
            key={provider.id}
            href={provider.start_url}
            className="btn-ghost flex w-full items-center justify-center gap-2"
          >
            <ProviderIcon id={provider.id} />
            {prefix} {provider.name}
          </a>
        ))}
      </div>
    </div>
  );
}
