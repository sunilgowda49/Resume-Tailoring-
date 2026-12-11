import { createClient, type SupabaseClient } from "@supabase/supabase-js";

let cachedClient: SupabaseClient | null = null;
let cachedKey = "";

export function getSupabaseClient(
  runtimeUrl?: string | null,
  runtimePublicKey?: string | null
): SupabaseClient | null {
  const url = (runtimeUrl || process.env.NEXT_PUBLIC_SUPABASE_URL || "").trim();
  const publicKey = (
    runtimePublicKey ||
    process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY ||
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY ||
    ""
  ).trim();

  if (!url || !publicKey) {
    return null;
  }

  const key = `${url}::${publicKey}`;
  if (cachedClient && cachedKey === key) {
    return cachedClient;
  }

  // Uses @supabase/supabase-js localStorage persistence so Auth works reliably
  // across both desktop web browsers and Capacitor Android WebViews.
  cachedClient = createClient(url, publicKey, {
    auth: {
      persistSession: true,
      autoRefreshToken: true,
      detectSessionInUrl: true,
    },
  });
  cachedKey = key;
  return cachedClient;
}
