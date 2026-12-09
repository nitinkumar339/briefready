import type { FindingStatus, PriorityLevel } from "@/types/analysis";

export const STATUS_LABELS: Record<FindingStatus, string> = {
  Confirmed: "Understood",
  Unclear: "Needs clarification",
  Missing: "Not provided yet",
  Conflict: "Potential conflict",
};

export const PRIORITY_LABELS: Record<PriorityLevel, string> = {
  Blocker: "Essential",
  Important: "Recommended",
  Optional: "Optional",
};

export interface ParameterGuidance {
  title: string;
  whyItMatters: string;
  example: string;
  multiline?: boolean;
}

export const PARAMETER_GUIDANCE: Record<string, ParameterGuidance> = {
  project_objective: {
    title: "Main Goal",
    whyItMatters:
      "Helps align the site structure and features around what success looks like for your business.",
    example: "Generate 50 qualified booking inquiries per month",
    multiline: true,
  },
  target_audience: {
    title: "Target Audience",
    whyItMatters:
      "Shapes the tone, navigation, and user journey for the people actually using your site.",
    example: "Local commuters and tourists booking rides on mobile",
  },
  website_type: {
    title: "Website Type",
    whyItMatters:
      "Determines the core architecture—such as a marketing site, booking platform, or online store.",
    example: "Online booking platform with driver tracking and payments",
  },
  pages_and_scope: {
    title: "Pages and Scope",
    whyItMatters:
      "Defines how large the project is and which screens need to be designed and built.",
    example: "Home, Book a Ride, Live Tracking, Pricing, Support",
    multiline: true,
  },
  features: {
    title: "Key Features",
    whyItMatters:
      "Clarifies the interactive capabilities your team needs so nothing critical is missed.",
    example: "Ride fare calculator, driver GPS map, SMS ride alerts",
    multiline: true,
  },
  user_authentication: {
    title: "Accounts and Login",
    whyItMatters:
      "Determines whether users need accounts, saved profiles, or role-based access.",
    example: "Email/phone login for riders and separate login for drivers",
  },
  payment_gateway: {
    title: "Online Payments",
    whyItMatters:
      "Identifies how payments will be processed and whether checkout or payouts are needed.",
    example: "Stripe for credit cards and Apple Pay",
  },
  design_direction: {
    title: "Look and Feel",
    whyItMatters:
      "Translates subjective style words into concrete visual references before design starts.",
    example: "Clean, high-contrast dark theme similar to Uber or Linear",
  },
  responsive_requirements: {
    title: "Mobile and Desktop Support",
    whyItMatters:
      "Ensures layouts and touch controls are prioritized for the devices your customers use most.",
    example: "Mobile-first design for riders on the go, plus desktop admin view",
  },
  integrations: {
    title: "Third-Party Tools",
    whyItMatters:
      "Reveals external services (maps, CRM, analytics, SMS) that need API connections.",
    example: "Google Maps for live routing and Twilio for SMS updates",
    multiline: true,
  },
  content_responsibility: {
    title: "Text and Photos",
    whyItMatters:
      "Clarifies who is providing copy, branding, and images so launch isn't delayed waiting for content.",
    example: "We will provide brand photos and copy; need help polishing headlines",
  },
  technology_constraints: {
    title: "Technical Preferences",
    whyItMatters:
      "Captures any required platforms, languages, or systems your team must work with.",
    example: "Prefer Next.js or WordPress; no custom legacy constraints",
  },
  hosting_and_deployment: {
    title: "Hosting and Launch Setup",
    whyItMatters:
      "Clarifies where the finished site will live and who manages the domain and servers.",
    example: "Host on Vercel with our existing custom domain",
  },
  timeline: {
    title: "Target Timeline",
    whyItMatters:
      "Helps scope what can realistically launch on time versus what belongs in phase two.",
    example: "Launch MVP within 8 weeks",
  },
  budget: {
    title: "Estimated Budget",
    whyItMatters:
      "Ensures recommended features and technical approach fit within your investment range.",
    example: "$10,000 – $15,000",
  },
  maintenance: {
    title: "Ongoing Support",
    whyItMatters:
      "Defines who handles updates, security patches, and small changes after launch.",
    example: "Monthly retainer for updates and bug fixes",
  },
};

export function getParameterTitle(parameterId: string, fallbackLabel?: string): string {
  return (
    PARAMETER_GUIDANCE[parameterId]?.title ??
    fallbackLabel ??
    parameterId.replace(/_/g, " ")
  );
}
