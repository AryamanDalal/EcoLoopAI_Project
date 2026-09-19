// Contact page shell: a server component that lays out the hero and the
// client-side ContactForm on the ocean gradient. All form logic lives in the
// ContactForm molecule.

import { ContactFormHero } from "@/components/atoms/ContactFormHero";
import { ContactForm } from "@/components/molecules/ContactForm";
import { NavLinkBar } from "@/components/organisms/NavLinkBar";

export default function Contact() {
    return (
        <main
            className="relative min-h-screen w-full bg-gradient-to-br
            from-[var(--ocean-start)]
            via-[var(--color-primary)]
            to-[var(--ocean-end)]
            text-[rgba(var(--color-secondary-rgb))]"
        >
            <NavLinkBar />

            <div className="container mx-auto px-6 pt-24 pb-16">
                <div className="max-w-4xl mx-auto">
                    <ContactFormHero />

                    <div className="bg-white/10 backdrop-blur-md rounded-2xl p-8 md:p-12 border border-white/20 shadow-2xl">
                        <ContactForm className="max-w-2xl mx-auto" />
                    </div>
                </div>
            </div>

            <div className="pointer-events-none absolute inset-0 bg-black/10" />
        </main>
    );
}
