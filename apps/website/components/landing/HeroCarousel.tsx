'use client';

import { useEffect, useState } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import Link from 'next/link';
import {
  ArrowRight,
  Building2,
  Check,
  ChevronLeft,
  ChevronRight,
  CircleDollarSign,
  House,
  Pause,
  Play,
  Sparkles,
  Users,
} from 'lucide-react';

const slides = [
  {
    eyebrow: 'PROPERTY, IN GOOD HANDS',
    title: 'Better property experiences start with people.',
    description:
      'A thoughtful agency platform connecting property owners, residents and the teams who care for every home.',
    image: '/images/landing/residential-property.jpg',
    accent: 'Built around the people behind every property',
    points: ['Property owners', 'Agency teams', 'Residents'],
  },
  {
    eyebrow: 'A CLEARER VIEW OF EVERY BRANCH',
    title: 'Bring the moving parts of property together.',
    description:
      'Keep portfolios, occupancy, rental finances, maintenance and branch operations connected in one dependable workspace.',
    image: '/images/landing/nairobi-skyline.jpg',
    accent: 'One connected operating picture',
    points: ['Portfolio oversight', 'Rental finances', 'Property operations'],
  },
  {
    eyebrow: 'FROM FIRST SEARCH TO MOVE-IN',
    title: 'Make finding and managing a home feel easier.',
    description:
      'Help people discover available homes while giving your teams a clearer path through viewings, onboarding and resident service.',
    image: '/images/landing/warm-interior.jpg',
    accent: 'A more considered rental journey',
    points: ['Available homes', 'Guided onboarding', 'Resident support'],
  },
];

export default function HeroCarousel() {
  const [activeIndex, setActiveIndex] = useState(0);
  const [autoPlay, setAutoPlay] = useState(true);
  const [pointerOver, setPointerOver] = useState(false);
  const prefersReducedMotion = useReducedMotion();
  const activeSlide = slides[activeIndex];

  useEffect(() => {
    if (prefersReducedMotion) setAutoPlay(false);
  }, [prefersReducedMotion]);

  useEffect(() => {
    if (!autoPlay || pointerOver || prefersReducedMotion) return;
    const timer = window.setInterval(() => {
      setActiveIndex((index) => (index + 1) % slides.length);
    }, 7000);
    return () => window.clearInterval(timer);
  }, [autoPlay, pointerOver, prefersReducedMotion]);

  function showPrevious() {
    setActiveIndex((index) => (index - 1 + slides.length) % slides.length);
  }

  function showNext() {
    setActiveIndex((index) => (index + 1) % slides.length);
  }

  return (
    <section
      id="top"
      aria-label="Legacy Agency highlights"
      aria-roledescription="carousel"
      className="relative isolate min-h-[690px] overflow-hidden bg-[#102820] text-white sm:min-h-[720px]"
      onMouseEnter={() => setPointerOver(true)}
      onMouseLeave={() => setPointerOver(false)}
    >
      <AnimatePresence initial={false}>
        <motion.img
          key={activeSlide.image}
          src={activeSlide.image}
          alt=""
          aria-hidden="true"
          className="absolute inset-0 size-full object-cover object-center"
          initial={prefersReducedMotion ? false : { opacity: 0, scale: 1.035 }}
          animate={{ opacity: 1, scale: 1 }}
          exit={prefersReducedMotion ? undefined : { opacity: 0 }}
          transition={{ duration: 1.1, ease: 'easeInOut' }}
        />
      </AnimatePresence>
      <div className="absolute inset-0 bg-gradient-to-r from-[#091b17] via-[#0b211b]/90 to-[#0c211b]/35" />
      <div className="absolute inset-0 bg-gradient-to-t from-[#091b17]/85 via-transparent to-[#091b17]/15" />
      <div className="landing-hero-orbit pointer-events-none absolute -right-36 top-14 hidden size-[36rem] rounded-full border border-white/10 lg:block" />
      <div className="landing-hero-orbit landing-hero-orbit-delayed pointer-events-none absolute -right-8 top-40 hidden size-[25rem] rounded-full border border-white/10 lg:block" />

      <div className="relative mx-auto flex min-h-[690px] max-w-7xl flex-col justify-center px-5 pb-24 pt-20 sm:min-h-[720px] sm:px-8 sm:pb-28">
        <div className="grid items-center gap-12 lg:grid-cols-[1.1fr_0.9fr]">
          <div className="max-w-3xl">
            <AnimatePresence mode="wait" initial={false}>
              <motion.div
                key={activeIndex}
                initial={prefersReducedMotion ? false : { opacity: 0, y: 14 }}
                animate={{ opacity: 1, y: 0 }}
                exit={prefersReducedMotion ? undefined : { opacity: 0, y: -8 }}
                transition={{ duration: 0.42, ease: 'easeOut' }}
                aria-live="polite"
                aria-atomic="true"
              >
                <p className="inline-flex items-center gap-2 rounded-full border border-emerald-100/20 bg-white/10 px-4 py-2 text-[10px] font-bold uppercase tracking-[0.2em] text-emerald-100 backdrop-blur-md sm:text-xs">
                  <Sparkles size={14} className="text-amber-200" />
                  {activeSlide.eyebrow}
                </p>
                <h1 className="mt-7 max-w-3xl font-serif text-5xl font-medium leading-[1.02] tracking-[-0.045em] sm:text-6xl lg:text-7xl">
                  {activeSlide.title}
                </h1>
                <p className="mt-6 max-w-2xl text-base leading-7 text-white/75 sm:text-lg sm:leading-8">
                  {activeSlide.description}
                </p>
                <div className="mt-8 flex flex-wrap gap-3">
                  <Link
                    href="#platform"
                    className="group inline-flex items-center gap-3 rounded-full bg-[#d7f06a] px-6 py-3.5 text-sm font-bold text-[#132c21] shadow-[0_8px_35px_rgba(215,240,106,0.22)] transition hover:-translate-y-0.5 hover:bg-[#e2f887] hover:shadow-[0_12px_42px_rgba(215,240,106,0.3)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-lime-200"
                  >
                    Explore the platform
                    <ArrowRight size={16} className="transition-transform group-hover:translate-x-1" />
                  </Link>
                  <Link
                    href="#homes"
                    className="inline-flex items-center gap-2 rounded-full border border-white/25 bg-white/[0.07] px-6 py-3.5 text-sm font-semibold text-white backdrop-blur-sm transition hover:border-white/50 hover:bg-white/15 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-white"
                  >
                    <House size={16} />
                    Find a home
                  </Link>
                </div>
                <div className="mt-10 flex flex-wrap gap-x-6 gap-y-3 border-t border-white/15 pt-5 text-xs font-medium text-white/75 sm:text-sm">
                  {activeSlide.points.map((point) => (
                    <span key={point} className="inline-flex items-center gap-2">
                      <Check size={14} className="text-[#d7f06a]" />
                      {point}
                    </span>
                  ))}
                </div>
              </motion.div>
            </AnimatePresence>
          </div>

          <div className="relative hidden min-h-[360px] items-center justify-center lg:flex">
            <div className="absolute right-8 top-3 flex size-64 items-center justify-center rounded-full border border-white/20 bg-white/[0.04] backdrop-blur-[2px]">
              <div className="flex size-48 items-center justify-center rounded-full border border-white/20 bg-white/[0.06]">
                <div className="flex size-32 flex-col items-center justify-center rounded-full border border-white/20 bg-[#102820]/65 text-center shadow-2xl backdrop-blur-md">
                  <Building2 size={26} className="text-[#d7f06a]" />
                  <span className="mt-3 text-[10px] font-bold uppercase tracking-[0.18em] text-white/80">Legacy Agency</span>
                  <span className="mt-1 text-[9px] text-white/55">Property, in good hands</span>
                </div>
              </div>
            </div>

            <div className="absolute bottom-8 left-0 max-w-[19rem] rounded-2xl border border-white/15 bg-[#102820]/75 p-5 shadow-[0_24px_70px_rgba(0,0,0,0.3)] backdrop-blur-xl">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-white/80">{activeSlide.accent}</span>
                <span className="grid size-8 place-items-center rounded-full bg-[#d7f06a]/15 text-[#d7f06a]">
                  {activeIndex === 0 ? <Users size={15} /> : activeIndex === 1 ? <CircleDollarSign size={15} /> : <House size={15} />}
                </span>
              </div>
              <div className="mt-4 flex gap-1.5">
                {activeSlide.points.map((point) => (
                  <span key={point} className="h-1.5 flex-1 rounded-full bg-gradient-to-r from-[#d7f06a]/75 to-white/20" />
                ))}
              </div>
              <p className="mt-3 text-[10px] text-white/55">People, property and practical workflows in one place.</p>
            </div>
          </div>
        </div>

        <div className="absolute bottom-7 left-5 right-5 flex items-center justify-between gap-5 sm:left-8 sm:right-8">
          <div className="flex items-center gap-2.5" role="group" aria-label="Choose a homepage slide">
            {slides.map((slide, index) => (
              <button
                key={slide.eyebrow}
                type="button"
                onClick={() => setActiveIndex(index)}
                aria-label={`Show slide ${index + 1}: ${slide.eyebrow.toLowerCase()}`}
                aria-pressed={activeIndex === index}
                className={`h-1.5 rounded-full transition-all duration-300 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-white ${
                  activeIndex === index ? 'w-10 bg-[#d7f06a]' : 'w-5 bg-white/40 hover:bg-white/75'
                }`}
              />
            ))}
            <span className="ml-2 text-[10px] font-semibold tracking-[0.16em] text-white/60">
              0{activeIndex + 1} <span className="text-white/35">/ 0{slides.length}</span>
            </span>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setAutoPlay((playing) => !playing)}
              aria-label={autoPlay && !prefersReducedMotion ? 'Pause slide rotation' : 'Play slide rotation'}
              className="grid size-9 place-items-center rounded-full border border-white/20 bg-white/10 text-white/80 transition hover:bg-white/20 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
            >
              {autoPlay && !prefersReducedMotion ? <Pause size={14} /> : <Play size={14} />}
            </button>
            <button
              type="button"
              onClick={showPrevious}
              aria-label="Previous slide"
              className="grid size-9 place-items-center rounded-full border border-white/20 bg-white/10 text-white transition hover:bg-white/20 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
            >
              <ChevronLeft size={17} />
            </button>
            <button
              type="button"
              onClick={showNext}
              aria-label="Next slide"
              className="grid size-9 place-items-center rounded-full border border-white/20 bg-white/10 text-white transition hover:bg-white/20 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
            >
              <ChevronRight size={17} />
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}
