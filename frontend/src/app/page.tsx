import { ClosingCtaSection } from "@/components/intro/ClosingCtaSection";
import { CustomCursor } from "@/components/intro/CustomCursor";
import { HeroSection } from "@/components/intro/HeroSection";
import { HowItWorksSection } from "@/components/intro/HowItWorksSection";
import { Navbar } from "@/components/intro/Navbar";
import { StorySection } from "@/components/intro/StorySection";

export default function HomePage() {
  return (
    <div className="min-h-screen overflow-x-clip bg-[#0b0a0d] text-[#f3f1ee]">
      <CustomCursor />
      <Navbar />
      <main>
        <HeroSection />
        <StorySection />
        <HowItWorksSection />
        <ClosingCtaSection />
      </main>
    </div>
  );
}
