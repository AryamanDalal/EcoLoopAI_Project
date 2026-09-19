// Types for the ContactForm molecule. Named ContactFormData rather than FormData so
// it is not confused with the DOM FormData class.

export interface ContactFormData {
    name: string;
    email: string;
    subject: string;
    message: string;
}

export interface ContactFormProps {
    className?: string;
}
