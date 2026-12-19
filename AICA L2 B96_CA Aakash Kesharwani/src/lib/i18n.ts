import { getUiLang } from "./storage";
const dict = {
  en: { feed: "Knowledge", find: "AI Match", dashboard: "Dashboard", studio: "Post Studio", wallet: "Wallet", logout: "Log out", profile: "Profile", home: "Home", chat: "Chat", call: "Call", history: "History", myProfile: "My profile" },
  hi: { feed: "ज्ञान", find: "AI मैच", dashboard: "डैशबोर्ड", studio: "पोस्ट स्टूडियो", wallet: "वॉलेट", logout: "लॉग आउट", profile: "प्रोफ़ाइल", home: "होम", chat: "चैट", call: "कॉल", history: "इतिहास", myProfile: "मेरी प्रोफ़ाइल" },
} as const;
export type Key = keyof typeof dict.en;
export const t = (k: Key) => dict[getUiLang()][k];
