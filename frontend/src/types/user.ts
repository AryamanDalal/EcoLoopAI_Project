// Client-side mirror of UserResponse in backend/app/api/v1/schemas/user_schemas.py,
// returned by /users/register, /users/profile and PUT /users/profile.
// email_status and admin_approval are the two gates a new account passes
// through before it may log in; the profile page shows a "verified" badge for
// the first and an "Account status" line while the second is not "approved".

export interface UserProfile {
    id: string;
    email: string;
    display_name: string | null;
    username: string | null;
    organization: string | null;
    bio: string | null;
    role: string;
    email_status: string;
    admin_approval: string;
    created_at: string;
}
