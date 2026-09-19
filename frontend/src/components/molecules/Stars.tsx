"use client";

// Five-star rating display (read-only); the rating is rounded to whole stars.

export default function Stars({ rating }: { rating: number }) {
    const full = Math.round(rating);
    return (
        <div aria-label={`Rating ${full} of 5`} className="inline-flex items-center gap-1">
            {Array.from({ length: 5 }).map((_, i) => (
                <svg
                    key={i}
                    width="16"
                    height="16"
                    viewBox="0 0 24 24"
                    className={i < full ? "text-cyan-300" : "text-white/25"}
                    fill="currentColor"
                >
                    <path d="M12 .587l3.668 7.431 8.2 1.192-5.934 5.787 1.401 8.173L12 18.896l-7.335 3.874 1.401-8.173L.132 9.21l8.2-1.192z" />
                </svg>
            ))}
        </div>
    );
}
