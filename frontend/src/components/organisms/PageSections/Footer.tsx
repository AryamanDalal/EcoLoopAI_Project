"use client";

// Site footer shown on the home page (see ConditionalFooter): lab contact block,
// logo and the GPLv3 source notice.

import { LinkButton } from "@/components/atoms/LinkButton";
import Image from "next/image";

type AddressBlock = {
    heading: string;
    address: string[];
};

const ADDRESSES: AddressBlock[] = [
    {
        heading: "Main Campus",
        address: ["The Hangar (LSRC A252)", "9 Circuit Dr,", "Durham, NC 27708"],
    },
    {
        heading: "Duke Marine Lab",
        address: ["The Boathouse", "135 Duke Marine Lab Rd.", "Beaufort, NC 28516"],
    },
];

export default function Footer() {
    return (
        <footer className="bg-slate-950 text-white">
            <div className="mx-auto grid max-w-6xl grid-cols-1 gap-10 px-6 py-10 md:grid-cols-12 md:py-20">
                <div className="md:col-span-7">
                    <h2 className="mb-6 text-lg font-semibold">Contact The MaRRS Lab</h2>
                    <div className="grid grid-cols-1 gap-8 sm:grid-cols-2">
                        {ADDRESSES.map((block) => (
                            <address key={block.heading} className="not-italic leading-relaxed">
                                <div className="mb-2 text-sm font-semibold uppercase text-white/70">
                                    {block.heading}
                                </div>
                                {block.address.map((line, i) => (
                                    <div key={i}>{line}</div>
                                ))}
                                {block.heading === "Main Campus" && (
                                    <div className="mt-4">
                                        <LinkButton
                                            href="mailto:marineuas@nicholas.duke.edu"
                                            className="w-full justify-center"
                                        >
                                            Email Us!
                                        </LinkButton>
                                    </div>
                                )}
                                {block.heading === "Duke Marine Lab" && (
                                    <div className="mt-4">
                                        <LinkButton
                                            href="https://marineuas.net/new/"
                                            className="w-full justify-center"
                                        >
                                            Main Site!
                                        </LinkButton>
                                    </div>
                                )}
                            </address>
                        ))}
                    </div>
                </div>

                <div className="md:col-span-5">
                    <div className="w-full max-w-[520px] md:ml-auto">
                        <Image
                            src="/misc-icons/logo.png"
                            alt="Marine Robotics & Remote Sensing"
                            width={1000}
                            height={400}
                            className="h-auto w-full rounded-xl"
                        />
                    </div>
                    <div className="mt-6 space-y-2 text-sm text-white/70 md:text-right">
                        <p>
                            © {new Date().getFullYear()} EcoLoop. Built with the Duke Marine
                            Robotics &amp; Remote Sensing (MaRRS) Lab.
                        </p>
                        <p>
                            Source code released under the{" "}
                            <a
                                href="https://www.gnu.org/licenses/gpl-3.0.html"
                                target="_blank"
                                rel="noreferrer"
                                className="underline underline-offset-4 hover:text-white"
                            >
                                GNU GPLv3
                            </a>
                            .
                        </p>
                    </div>
                </div>
            </div>
        </footer>
    );
}
