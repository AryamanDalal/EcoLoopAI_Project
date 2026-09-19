"use client";

// Contact form with client-side validation that posts to the backend contact
// endpoint via apiService. Field errors clear as the user edits; the submit button
// is disabled while a request is in flight.

import { Input } from "@/components/atoms/Input";
import { ButtonVariant, SimpleButton } from "@/components/atoms/SimpleButton";
import { apiService } from "@/lib/api";
import React, { useState } from "react";
import type { ContactFormData, ContactFormProps } from "./ContactForm.types";

export const ContactForm: React.FC<ContactFormProps> = ({ className = "" }) => {
    const [formData, setFormData] = useState<ContactFormData>({
        name: "",
        email: "",
        subject: "",
        message: "",
    });

    const [errors, setErrors] = useState<Partial<ContactFormData>>({});
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [statusMessage, setStatusMessage] = useState<string | null>(null);
    const [statusVariant, setStatusVariant] = useState<"success" | "error" | null>(null);

    const handleInputChange = (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
        const { name, value } = e.target;
        setFormData((prev) => ({ ...prev, [name]: value }));

        if (errors[name as keyof ContactFormData]) {
            setErrors((prev) => ({ ...prev, [name]: "" }));
        }
    };

    const validateForm = (): boolean => {
        const newErrors: Partial<ContactFormData> = {};

        if (!formData.name.trim()) newErrors.name = "Name is required";
        if (!formData.email.trim()) {
            newErrors.email = "Email is required";
        } else if (!/\S+@\S+\.\S+/.test(formData.email)) {
            newErrors.email = "Email is invalid";
        }
        if (!formData.subject.trim()) newErrors.subject = "Subject is required";
        if (!formData.message.trim()) newErrors.message = "Message is required";

        setErrors(newErrors);
        return Object.keys(newErrors).length === 0;
    };

    const handleSubmit = async (e: React.FormEvent) => {
        e.preventDefault();

        if (!validateForm()) return;

        setIsSubmitting(true);
        setStatusMessage(null);
        setStatusVariant(null);

        try {
            await apiService.submitContact(formData);
            setFormData({ name: "", email: "", subject: "", message: "" });
            setStatusMessage("Thanks for reaching out! We'll respond shortly.");
            setStatusVariant("success");
        } catch (err) {
            console.error(err);
            setStatusMessage(err instanceof Error ? err.message : "Failed to send message.");
            setStatusVariant("error");
        } finally {
            setIsSubmitting(false);
        }
    };

    return (
        <form onSubmit={handleSubmit} className={`space-y-6 ${className}`}>
            <Input
                label="Your Name"
                name="name"
                value={formData.name}
                onChange={handleInputChange}
                placeholder="Please enter your name"
                error={errors.name}
                required
            />

            <Input
                label="Email Address"
                name="email"
                type="email"
                value={formData.email}
                onChange={handleInputChange}
                placeholder="your.email@example.com"
                error={errors.email}
                required
            />

            <Input
                label="Subject"
                name="subject"
                value={formData.subject}
                onChange={handleInputChange}
                placeholder="What's this about?"
                error={errors.subject}
                required
            />

            <Input
                label="Your Message"
                name="message"
                value={formData.message}
                onChange={handleInputChange}
                placeholder="Tell us your feedback, ask us about features, or just say hello..."
                error={errors.message}
                multiline
                required
            />

            {statusMessage && (
                <p
                    className={`text-sm ${statusVariant === "success" ? "text-emerald-200" : "text-red-300"}`}
                >
                    {statusMessage}
                </p>
            )}

            <div className="flex justify-end">
                <SimpleButton type="submit" variant={ButtonVariant.PRIMARY} loading={isSubmitting}>
                    {isSubmitting ? "Sending..." : "Send Message"}
                </SimpleButton>
            </div>
        </form>
    );
};
