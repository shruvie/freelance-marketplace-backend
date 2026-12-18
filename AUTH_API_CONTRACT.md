# Authentication & Onboarding API Contract

This document provides the complete, authoritative API specification and contract for the **Authentication, User Session, and Onboarding Lifecycle System** in the Freelance Marketplace application.

---

## Table of Contents
1. [Architecture & Protocol Overview](#1-architecture--protocol-overview)
2. [Data Models & Database Schema](#2-data-models--database-schema)
3. [Reverse Proxy & URL Routing](#3-reverse-proxy--url-routing)
4. [Authentication API Contract](#4-authentication-api-contract)
   - [4.1 User Registration (`POST /api/auth/register`)](#41-user-registration-post-apiauthregister)
   - [4.2 Email & Password Login (`POST /api/auth/login`)](#42-email--password-login-post-apiauthlogin)
   - [4.3 Google OAuth Login (`POST /api/auth/google`)](#43-google-oauth-login-post-apiauthgoogle)
   - [4.4 Refresh Token (`POST /api/auth/refresh`)](#44-refresh-token-post-apiauthrefresh)
   - [4.5 Logout (`POST /api/auth/logout`)](#45-logout-post-apiauthlogout)
   - [4.6 Password Reset & Email Verification](#46-password-reset--email-verification)
5. [User & Session Verification API Contract](#5-user--session-verification-api-contract)
   - [5.1 Get Current Authenticated User (`GET /api/users/me`)](#51-get-current-authenticated-user-get-apiusersme)
   - [5.2 Update Profile & Media Upload (`PUT /api/users/profile`)](#52-update-profile--media-upload-put-apiusersprofile)
6. [Onboarding Lifecycle API Contract](#6-onboarding-lifecycle-api-contract)
   - [6.1 Get Onboarding Status (`GET /api/users/onboarding/status`)](#61-get-onboarding-status-get-apiusersonboardingstatus)
   - [6.2 Start Onboarding (`POST /api/users/onboarding/start`)](#62-start-onboarding-post-apiusersonboardingstart)
   - [6.3 Save Onboarding Step (`PUT /api/users/onboarding/step`)](#63-save-onboarding-step-put-apiusersonboardingstep)
   - [6.4 Complete Onboarding (`POST /api/users/onboarding/complete`)](#64-complete-onboarding-post-apiusersonboardingcomplete)
7. [Frontend Integration Guidelines](#7-frontend-integration-guidelines)

---

## 1. Architecture & Protocol Overview

The system uses standard **OAuth 2.0 Password Grant** with **JWT (JSON Web Tokens)** signed using the `HS256` HMAC-SHA256 algorithm.

```
┌─────────────────────────────────┐
│        Next.js Frontend         │  (Port 3001)
│      localStorage: "token"      │
└────────────────┬────────────────┘
                 │ Calls /api/proxy/*
                 ▼
┌─────────────────────────────────┐
│     Next.js API Reverse Proxy   │  Eliminates browser CORS
│   (/api/proxy/[...path]/route)  │
└────────────────┬────────────────┘
                 │ Forwards to BACKEND_API_URL
                 ▼
┌─────────────────────────────────┐
│         FastAPI Backend         │  Validates Passwords with Argon2/Bcrypt
│      (Local / Render Cloud)     │  Signs & Verifies JWT Access Tokens
└────────────────┬────────────────┘
                 │
      ┌──────────┴──────────┐
      ▼                     ▼
┌───────────────┐     ┌───────────────┐
│ Neon Postgres │     │  Cloudinary   │
│   Database    │     │ Media Storage │
└───────────────┘     └───────────────┘
```

- **Token Type**: Bearer Token
- **Token Delivery**: Header `Authorization: Bearer <access_token>`
- **Token Payload**:
  ```json
  {
    "sub": "user@example.com",
    "role": "freelancer",
    "exp": 1731000000
  }
  ```
- **Password Security**: Passwords are never stored in plaintext. They are hashed using `passlib` with Argon2 and Bcrypt.

---

## 2. Data Models & Database Schema

### `User` Table (`users`)
| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `Integer` | Primary Key, Auto-increment | Unique user identifier |
| `email` | `String` | Unique, Not Null, Indexed | User login email |
| `name` | `String` | Nullable | Full display name |
| `hashed_password` | `String` | Not Null | Argon2 / Bcrypt password hash |
| `role` | `String` | Not Null | `freelancer` or `client` |
| `is_active` | `Boolean` | Default: `true` | Account active flag |
| `is_verified` | `Boolean` | Default: `false` | Email verification flag |
| `onboarding_status` | `String` | Default: `"NOT_STARTED"` | States: `NOT_STARTED`, `IN_PROGRESS`, `COMPLETED` |
| `onboarding_step` | `Integer` | Default: `1` | Saved step index (1 through 7) |
| `onboarding_completed_at` | `DateTime` | Nullable | Timestamp when onboarding completed |
| `email_verified_at` | `DateTime` | Nullable | Timestamp when email was verified |
| `created_at` | `DateTime` | Default: `now()` | Account creation timestamp |

### `Profile` Table (`profiles`)
| Column | Type | Description |
|---|---|---|
| `id` | `Integer` | Primary Key, Auto-increment |
| `user_id` | `Integer` | Foreign Key (`users.id`), Unique |
| `profile_image` | `String` | Cloudinary HTTPS image URL |
| `title` | `String` | Freelancer professional title |
| `bio` | `Text` | Short bio or summary |
| `location` | `String` | Physical / Geocoded location |
| `experience_years` | `Integer` | Years of industry experience |
| `hourly_rate` | `Float` | Hourly rate in USD |
| `min_budget` | `Float` | Minimum accepted project budget |
| `skills` | `ARRAY(String)` | Array of skill tags |
| `services_offered` | `String` | Services description |
| `preferred_project_type` | `String` | `fixed`, `hourly`, or `both` |
| `availability` | `String` | `now`, `part`, `full` |
| `expected_hours` | `String` | Work availability (e.g., `40h/week`) |
| `portfolio_url` | `String` | Portfolio / personal website URL |
| `linkedin_url` | `String` | LinkedIn profile URL |
| `github_url` | `String` | GitHub / Behance profile URL |
| `client_type` | `String` | `Individual`, `Startup`, `Agency`, etc. |
| `company_name` | `String` | Organization / business name |
| `company_size` | `String` | Company employee count range |
| `industry` | `String` | Industry domain |
| `website` | `String` | Company website URL |
| `currency` | `String` | Preferred currency (`USD`, `EUR`, `GBP`, `INR`) |
| `payment_method` | `String` | Payment setup preference |

---

## 3. Reverse Proxy & URL Routing

In development and production, the Next.js frontend calls the backend through `/api/proxy/*`:

| Client Call Path | Proxied Target Path | Backend Handler |
|---|---|---|
| `POST /api/proxy/auth/register` | `POST /api/auth/register` | `auth.register` |
| `POST /api/proxy/auth/login` | `POST /api/auth/login` | `auth.login` |
| `POST /api/proxy/auth/google` | `POST /api/auth/google` | `auth.google_auth` |
| `GET /api/proxy/users/me` | `GET /api/users/me` | `users.get_current_user` |
| `PUT /api/proxy/users/profile` | `PUT /api/users/profile` | `users.update_profile` |
| `GET /api/proxy/users/onboarding/status` | `GET /api/users/onboarding/status` | `users.get_onboarding_status` |
| `POST /api/proxy/users/onboarding/start` | `POST /api/users/onboarding/start` | `users.start_onboarding` |
| `PUT /api/proxy/users/onboarding/step` | `PUT /api/users/onboarding/step` | `users.update_onboarding_step` |
| `POST /api/proxy/users/onboarding/complete` | `POST /api/users/onboarding/complete` | `users.complete_onboarding` |

---

## 4. Authentication API Contract

### 4.1 User Registration (`POST /api/auth/register`)

Creates a new account, generates password hash, initializes the `User` and empty `Profile` records.

- **URL**: `/api/auth/register`
- **Method**: `POST`
- **Auth Required**: No (Public)
- **Headers**:
  ```http
  Content-Type: application/json
  ```

#### Request Payload
```json
{
  "email": "jane.doe@example.com",
  "password": "SecurePassword123!",
  "full_name": "Jane Doe",
  "role": "freelancer"
}
```

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `email` | `string` | **Yes** | Valid RFC email address | User's unique login email |
| `password` | `string` | **Yes** | Min 6 characters | Plaintext password to be hashed |
| `full_name` | `string` | **Yes** | Non-empty | Full name of the user |
| `role` | `string` | **Yes** | `"freelancer"` or `"client"` | Account role |

#### Success Response (`HTTP 200 OK`)
```json
{
  "id": 42,
  "email": "jane.doe@example.com",
  "name": "Jane Doe",
  "role": "freelancer",
  "is_active": true,
  "is_verified": false,
  "onboarding_status": "NOT_STARTED",
  "onboarding_step": 1,
  "onboarding_completed_at": null,
  "email_verified_at": null,
  "profile": {
    "profile_image": null,
    "bio": null,
    "location": null,
    "hourly_rate": null,
    "experience_years": null,
    "title": null,
    "skills": null
  },
  "skills": []
}
```

#### Error Responses
- **`HTTP 400 Bad Request`** (Duplicate Email):
  ```json
  {
    "detail": "Email already registered"
  }
  ```
- **`HTTP 422 Unprocessable Entity`** (Validation Error):
  ```json
  {
    "detail": [
      {
        "loc": ["body", "email"],
        "msg": "value is not a valid email address",
        "type": "value_error"
      }
    ]
  }
  ```

---

### 4.2 Email & Password Login (`POST /api/auth/login`)

Authenticates an existing user and returns JWT bearer tokens. Implements standard OAuth2 Password Request Form specification.

- **URL**: `/api/auth/login`
- **Method**: `POST`
- **Auth Required**: No (Public)
- **Headers**:
  ```http
  Content-Type: application/x-www-form-urlencoded
  ```

#### Request Payload (URL-Encoded)
```
username=jane.doe%40example.com&password=SecurePassword123!
```

| Field | Type | Required | Description |
|---|---|---|---|
| `username` | `string` | **Yes** | User's email address |
| `password` | `string` | **Yes** | Plaintext user password |

#### Success Response (`HTTP 200 OK`)
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJqYW5lLmRvZUBleGFtcGxlLmNvbSIsInJvbGUiOiJmcmVlbGFuY2VyIiwiZXhwIjoxNzMxMDAwMDAwfQ...",
  "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer"
}
```

#### Error Responses
- **`HTTP 400 Bad Request`** (Invalid Credentials):
  ```json
  {
    "detail": "Incorrect email or password"
  }
  ```

---

### 4.3 Google OAuth Login (`POST /api/auth/google`)

Authenticates a user via Google Identity Services. Validates the incoming token with Google's API. If the user does not exist in the database, automatically provisions the account.

- **URL**: `/api/auth/google`
- **Method**: `POST`
- **Auth Required**: No (Public)
- **Headers**:
  ```http
  Content-Type: application/json
  ```

#### Request Payload
```json
{
  "token": "ya29.a0AfH6SMDh... or eyJhbGciOiJSUzI1NiIs...",
  "role": "freelancer"
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `token` | `string` | **Yes** | Google OAuth2 Access Token or OpenID Connect ID Token |
| `role` | `string` | Optional | Role assigned if account is newly created (Default: `"freelancer"`) |

#### Success Response (`HTTP 200 OK`)
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer"
}
```

#### Error Responses
- **`HTTP 400 Bad Request`** (Invalid or Expired Google Token):
  ```json
  {
    "detail": "Invalid Google token"
  }
  ```

---

### 4.4 Refresh Token (`POST /api/auth/refresh`)

Exchanges a valid refresh token for a newly issued access token.

- **URL**: `/api/auth/refresh`
- **Method**: `POST`
- **Auth Required**: Bearer Token or Body Token
- **Headers**:
  ```http
  Content-Type: application/json
  Authorization: Bearer <refresh_token>
  ```

#### Success Response (`HTTP 200 OK`)
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer"
}
```

---

### 4.5 Logout (`POST /api/auth/logout`)

Client clears local token storage.

- **URL**: `/api/auth/logout`
- **Method**: `POST`
- **Headers**:
  ```http
  Authorization: Bearer <access_token>
  ```
- **Client Action**: `localStorage.removeItem('token')` and redirect to `/`.

---

### 4.6 Password Reset & Email Verification

- `POST /api/auth/forgot-password`
  - **Payload**: `{"email": "user@example.com"}`
  - **Response**: `{"message": "Password reset email sent if account exists"}`
- `POST /api/auth/reset-password`
  - **Payload**: `{"token": "<reset_token>", "new_password": "<new_pwd>"}`
  - **Response**: `{"message": "Password reset successfully"}`
- `POST /api/auth/verify-email`
  - **Payload**: `{"token": "<verification_token>"}`
  - **Response**: `{"message": "Email verified successfully"}`

---

## 5. User & Session Verification API Contract

### 5.1 Get Current Authenticated User (`GET /api/users/me`)

Fetches the profile and onboarding state of the currently authenticated user identified by the Bearer JWT token.

- **URL**: `/api/users/me`
- **Method**: `GET`
- **Auth Required**: **Yes** (`Bearer <access_token>`)
- **Headers**:
  ```http
  Authorization: Bearer <access_token>
  Content-Type: application/json
  ```

#### Success Response (`HTTP 200 OK`)
```json
{
  "id": 42,
  "email": "jane.doe@example.com",
  "name": "Jane Doe",
  "role": "freelancer",
  "is_active": true,
  "is_verified": false,
  "onboarding_status": "IN_PROGRESS",
  "onboarding_step": 3,
  "onboarding_completed_at": null,
  "email_verified_at": null,
  "profile": {
    "profile_image": "https://res.cloudinary.com/dvngb5c6v/image/upload/v1/profile.jpg",
    "title": "Full Stack Developer",
    "bio": "Building scalable web apps.",
    "location": "Noida, Uttar Pradesh, India",
    "hourly_rate": 65.0,
    "experience_years": 4,
    "skills": ["React.js", "Next.js", "Python", "FastAPI"],
    "services_offered": "Full-stack SaaS development",
    "preferred_project_type": "hourly",
    "availability": "full",
    "expected_hours": "40 hrs/week",
    "portfolio_url": "https://janedoe.dev",
    "linkedin_url": "https://linkedin.com/in/janedoe",
    "github_url": "https://github.com/janedoe"
  },
  "skills": []
}
```

#### Error Responses
- **`HTTP 401 Unauthorized`**:
  ```json
  {
    "detail": "Could not validate credentials"
  }
  ```

---

### 5.2 Update Profile & Media Upload (`PUT /api/users/profile`)

Uploads avatars to Cloudinary and updates user profile data. Supports both `multipart/form-data` and standard form encoding.

- **URL**: `/api/users/profile`
- **Method**: `PUT`
- **Auth Required**: **Yes** (`Bearer <access_token>`)
- **Headers**:
  ```http
  Authorization: Bearer <access_token>
  Content-Type: multipart/form-data
  ```

#### Request Payload (`multipart/form-data`)
| Parameter | Type | Required | Description |
|---|---|---|---|
| `profile_picture` | `File (Binary)` | Optional | Avatar or company logo image file (PNG/JPG/WEBP, max 5MB) |
| `title` | `string` | Optional | Professional headline |
| `bio` | `string` | Optional | Short autobiography |
| `location` | `string` | Optional | Geocoded location |
| `skills` | `string[]` | Optional | Array of skill strings |
| `hourly_rate` | `float` | Optional | Hourly rate in USD |
| `company_name` | `string` | Optional | Client organization name |
| `client_type` | `string` | Optional | Client classification |

#### Success Response (`HTTP 200 OK`)
```json
{
  "message": "Profile updated successfully",
  "profile_image": "https://res.cloudinary.com/dvngb5c6v/image/upload/v1730999999/avatar.jpg"
}
```

---

## 6. Onboarding Lifecycle API Contract

The onboarding lifecycle enforces a 3-state state machine:
```
[ NOT_STARTED ]  ──(startOnboarding)──>  [ IN_PROGRESS ]  ──(completeOnboarding)──>  [ COMPLETED ]
```

### 6.1 Get Onboarding Status (`GET /api/users/onboarding/status`)

- **URL**: `/api/users/onboarding/status`
- **Method**: `GET`
- **Auth Required**: **Yes** (`Bearer <access_token>`)

#### Success Response (`HTTP 200 OK`)
```json
{
  "onboarding_status": "IN_PROGRESS",
  "onboarding_step": 2,
  "onboarding_completed_at": null,
  "email_verified_at": null,
  "is_verified": false,
  "role": "freelancer",
  "profile": {
    "location": "Noida, Uttar Pradesh, India"
  }
}
```

---

### 6.2 Start Onboarding (`POST /api/users/onboarding/start`)

Transitions state from `NOT_STARTED` to `IN_PROGRESS` when user begins onboarding.

- **URL**: `/api/users/onboarding/start`
- **Method**: `POST`
- **Auth Required**: **Yes** (`Bearer <access_token>`)
- **Headers**:
  ```http
  Authorization: Bearer <access_token>
  ```

#### Success Response (`HTTP 200 OK`)
```json
{
  "onboarding_status": "IN_PROGRESS",
  "onboarding_step": 1,
  "onboarding_completed_at": null,
  "role": "freelancer"
}
```

---

### 6.3 Save Onboarding Step (`PUT /api/users/onboarding/step`)

Persists the input data for an individual onboarding step to the database and advances the user's saved step index.

- **URL**: `/api/users/onboarding/step`
- **Method**: `PUT`
- **Auth Required**: **Yes** (`Bearer <access_token>`)
- **Headers**:
  ```http
  Authorization: Bearer <access_token>
  Content-Type: application/json
  ```

#### Request Payload Examples

##### Freelancer Step 1 (Location):
```json
{
  "step": 1,
  "location": "Noida, Uttar Pradesh, India"
}
```

##### Freelancer Step 2 (Title & Bio):
```json
{
  "step": 2,
  "title": "Full Stack Developer",
  "bio": "Building scalable web apps.",
  "experience_years": 4,
  "employment_status": "freelancer"
}
```

##### Freelancer Step 4 (Skills):
```json
{
  "step": 4,
  "skills": ["React.js", "Next.js", "Python", "FastAPI"]
}
```

##### Client Step 3 (Company Details):
```json
{
  "step": 3,
  "company_name": "Acme Innovations",
  "industry": "Artificial Intelligence",
  "company_size": "11-50",
  "website": "https://acme.example.com"
}
```

#### Success Response (`HTTP 200 OK`)
```json
{
  "onboarding_status": "IN_PROGRESS",
  "onboarding_step": 2,
  "onboarding_completed_at": null,
  "role": "freelancer",
  "profile": {
    "location": "Noida, Uttar Pradesh, India"
  }
}
```

---

### 6.4 Complete Onboarding (`POST /api/users/onboarding/complete`)

Validates on the server side that all mandatory fields are present before transitioning state to `COMPLETED`. Cannot be bypassed by frontend flags.

- **URL**: `/api/users/onboarding/complete`
- **Method**: `POST`
- **Auth Required**: **Yes** (`Bearer <access_token>`)
- **Headers**:
  ```http
  Authorization: Bearer <access_token>
  ```

#### Required Fields Validated on Server:
- **Freelancer**: `location`, `title`, and at least 1 `skill`.
- **Client**: `location` and (`company_name` or `client_type`).

#### Success Response (`HTTP 200 OK`)
```json
{
  "onboarding_status": "COMPLETED",
  "onboarding_step": 7,
  "onboarding_completed_at": "2026-11-07T03:30:00Z",
  "role": "freelancer"
}
```

#### Error Response (`HTTP 400 Bad Request` if incomplete):
```json
{
  "detail": "Incomplete freelancer onboarding. Missing required fields: title, skills."
}
```

---

## 7. Frontend Integration Guidelines

### 7.1 How Tokens are Injected
Every authenticated request in [`web/src/lib/api.js`](file:///c:/Users/lenovo/Freelance-Marketplace/web/src/lib/api.js) calls `getHeaders()`:
```javascript
export const getHeaders = () => {
  const token = typeof window !== 'undefined' ? localStorage.getItem('token') : null;
  return {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {})
  };
};
```

### 7.2 Route Guarding (`AuthGuard.js`)
Protected dashboards (`/freelancer/*` and `/client/*`) are wrapped with [`<AuthGuard>`](file:///c:/Users/lenovo/Freelance-Marketplace/web/src/components/AuthGuard.js):
- Checks for token existence in `localStorage`.
- Calls `GET /api/proxy/users/me`.
- If `onboarding_status !== 'COMPLETED'`, redirects automatically to `/onboarding`.
- If unauthorized role, redirects to the user's appropriate portal.

### 7.3 Graceful Fallback Strategy
If the remote cloud backend is cold-starting or hasn't deployed a newly published route, `web/src/lib/api.js` automatically catches `404` errors and falls back to saving through `PUT /api/proxy/users/profile`, preventing breaking errors in the user interface.
