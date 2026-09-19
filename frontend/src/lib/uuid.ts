// Best-effort UUID v4 generator for client-side ids (chat message keys).
//
// crypto.randomUUID() is only available in secure contexts (https:// or
// localhost) and in Safari >= 15.4, so a dev server reached via a LAN IP or an
// older WebKit would throw. We fall back to crypto.getRandomValues laid out as
// an RFC 4122 v4 UUID and, as a last resort, to a time + Math.random id that is
// unique enough for React keys but must never be used for anything
// security-sensitive.

type CryptoLike = {
    randomUUID?: () => string;
    getRandomValues?: (array: Uint8Array) => Uint8Array;
};

function getCrypto(): CryptoLike | undefined {
    return (globalThis as unknown as { crypto?: CryptoLike }).crypto;
}

export function safeUUID(): string {
    const c = getCrypto();

    if (typeof c?.randomUUID === "function") {
        return c.randomUUID();
    }

    if (typeof c?.getRandomValues === "function") {
        const bytes = new Uint8Array(16);
        c.getRandomValues(bytes);

        // RFC 4122 v4: version nibble and variant bits.
        bytes[6] = (bytes[6] & 0x0f) | 0x40;
        bytes[8] = (bytes[8] & 0x3f) | 0x80;

        const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
        return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
    }

    return `id-${Date.now().toString(16)}-${Math.random().toString(16).slice(2)}-${Math.random().toString(16).slice(2)}`;
}
