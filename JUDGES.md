# NERDANT
[Research Paper](/JUDGES/NERDANT_Research_Paper.pdf),      
[A video presentation of our project including proof, real time testing and review ](/JUDGES/MVP/Hardware/NERDANT.mp4)

### A Mobile Environmental Monitoring & Desert Conservation Platform

> **Show your working MVP. Demonstrate the technology. Prove the impact.**

NERDANT is an environmental technology platform designed to support desert conservation through artificial intelligence, portable environmental monitoring, and innovative environmental demonstrations.

Our MVP consists of three integrated modules, each addressing a different environmental challenge.

---

## 1. Project Overview

| Module | Purpose | Core Technology |
|---|---|---|
| Clean Camp | Detect and verify campsite waste removal | AI / Computer Vision |
| UAE Environmental Heat Map | Monitor environmental conditions across surveyed locations | ESP32 / Sensors / GPS |
| Eco Impact | Demonstrate our proposed exhaust-related environmental concept | Hardware Prototype / Simulation |

**Our objective:** Build a practical technology platform that encourages responsible camping, supports environmental monitoring, and promotes sustainable innovation in the UAE.

---

## 2. Working MVP Demonstration

The following sections contain evidence of our actual working prototype.

| Demonstration | Evidence |
|---|---|
| Hardware | [Hardware](/JUDGES/MVP/Hardware/NERDANT.mp4) |
| How it works| [How it works](/JUDGES/MVP/How_it_works/How_it_works.pdf) |
| Hardware Demonstration | [Technical notes](/JUDGES/MVP/Technical_notes/NERDANT_Technical_Note.pdf) |
| Novelty | [Novelty](/JUDGES/MVP/Novelty/NOVELTY%20OF%20NERDANT.pdf) |
| What is real | [What is real](/JUDGES/MVP/What_is_real/what_is_real.pdf) |

---

## 3. How It Works

NERDANT connects three environmental modules through one mobile-first application.

### A. Clean Camp — AI Waste Detection

**Problem:** Waste left behind at desert campsites can damage the environment and create additional cleaning requirements.

**Solution:** An AI-assisted campsite handover and cleanliness verification system.

**Workflow:**

1. A visitor opens Clean Camp and selects their campsite.
2. The phone camera captures multiple images of the campsite.
3. The AI model identifies visible waste and classifies detected objects.
4. The application displays waste categories and detection counts.
5. The visitor cleans the campsite.
6. A second scan identifies remaining visible waste.
7. The application calculates an estimated cleanup percentage.
8. If waste remains, the visitor can request assistance from a cleaner.

**Cleanup calculation:**

\[
\text{Cleanup \%} =
\frac{\text{Initial detections - Remaining detections}}
{\text{Initial detections}}\times100
\]



### B. UAE Environmental Heat Map

**Problem:** Environmental conditions can vary between different desert locations, but visitors may not have access to location-specific survey information.

**Solution:** A portable environmental monitoring module that collects readings at different locations and visualises them on an interactive map.

**Workflow:**

1. The portable sensor module is taken to a survey location.
2. Environmental sensors collect available measurements.
3. GPS records the geographical location.
4. Readings are transmitted to the application.
5. The backend stores the readings with their location and timestamp.
6. The application displays surveyed locations on an interactive UAE map.
7. Users can explore different environmental measurement layers.

**Measurements:**
- Temperature
- PM2.5
- PM10
- Noise level
- GPS coordinates


### C. Eco Impact — Exhaust Demonstration

**Objective:** Demonstrate our proposed approach to environmental contribution through an exhaust-related prototype concept.

The MVP includes a visual demonstration of the proposed mechanism, allowing judges to understand the concept and its intended operation.

The current demonstration should be distinguished from a scientifically validated exhaust-treatment system.

**Demonstration components:**
- Simulated exhaust monitoring.
- Visual smoke-detection indication.
- Prototype mechanism demonstration.
- Eco-contribution interface.
- Illustrative output statistics.



---



## 8. How to Run the MVP

the details are available at the [Readme.md](/README.md)

## 9. Demonstration Evidence

All supporting photographs, videos and technical evidence are organised below.

all are given in the [link](/JUDGES/MVP/Hardware/NERDANT.mp4)

## 10. Our Vision

NERDANT aims to demonstrate how accessible artificial intelligence, electronics and software engineering can work together to address environmental challenges.

Our MVP is the first step towards a larger environmental platform that can support cleaner campsites, better environmental awareness and sustainable innovation across the UAE.

**Built with technology. Driven by sustainability. Designed for the desert.**

---

<p align="center">

**NERDANT**

*Protecting the desert, one innovation at a time.*

</p>