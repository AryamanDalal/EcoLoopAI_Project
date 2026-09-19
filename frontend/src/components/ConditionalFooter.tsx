"use client";

// Renders the site Footer only on the home page; tool pages and the background
// player are full-viewport experiences where a footer would intrude.

import { usePathname } from "next/navigation";
import Footer from "@/components/organisms/PageSections/Footer";

export default function ConditionalFooter() {
    const pathname = usePathname();
    if (pathname === "/") {
        return <Footer />;
    }
    return null;
}
