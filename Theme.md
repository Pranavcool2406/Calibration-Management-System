# 🍏 iOS-Inspired Web App Theme Guide

A clean, minimal, and aesthetic design system inspired by Apple's iOS interface.
This theme focuses on clarity, typography, spacing, and smooth user experience for modern web applications.

---

## 🎯 Design Principles

* **Minimalism First** — Keep only what matters
* **Clarity & Hierarchy** — Guide user attention naturally
* **Consistency** — Maintain uniform UI patterns
* **Soft Depth** — Use subtle shadows instead of hard borders
* **Fluid Interaction** — Smooth and natural animations

---

## 🎨 Color System

### Primary Colors

* Primary Blue: `#007AFF`
* Accent Blue: `#0A84FF`

### Neutral Colors

* Background Light: `#F5F5F7`
* Background Dark: `#1C1C1E`
* Card Background: `#FFFFFF`
* Secondary Background: `#EFEFF4`

### Text Colors

* Primary Text: `#000000`
* Secondary Text: `#6E6E73`
* Muted Text: `#8E8E93`

### System Colors

* Success: `#34C759`
* Warning: `#FF9500`
* Error: `#FF3B30`

---

## ✍️ Typography

### Font Stack

Use system fonts for native iOS feel:

```
font-family: -apple-system, BlinkMacSystemFont, "San Francisco", "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
```

### Type Scale

| Element     | Size | Weight |
| ----------- | ---- | ------ |
| Large Title | 34px | 700    |
| Title 1     | 28px | 600    |
| Title 2     | 22px | 600    |
| Title 3     | 20px | 500    |
| Body        | 16px | 400    |
| Caption     | 13px | 400    |

### Rules

* Line height: `1.4 – 1.6`
* Keep spacing consistent
* Avoid too many font weights
* Use bold only for emphasis

---

## 📐 Spacing System

Based on 8px grid:

| Size | Value |
| ---- | ----- |
| XS   | 4px   |
| SM   | 8px   |
| MD   | 16px  |
| LG   | 24px  |
| XL   | 32px  |

---

## 🧱 Layout Guidelines

* Max width: `1200px`
* Horizontal padding: `16px – 24px`
* Use Flexbox or CSS Grid
* Maintain clean whitespace
* Avoid overcrowding UI

---

## 🧊 Components

### Buttons

* Border radius: `12px`
* Padding: `10px 16px`
* Font weight: `500`

**Primary Button**

```
background: #007AFF;
color: #FFFFFF;
border: none;
```

**Secondary Button**

```
background: #EFEFF4;
color: #000000;
border: none;
```

---

### Cards

* Background: `#FFFFFF`
* Border radius: `16px`
* Padding: `16px`

```
box-shadow: 0 4px 20px rgba(0, 0, 0, 0.05);
```

---

### Input Fields

* Border radius: `10px`
* Padding: `12px`
* Border: `1px solid #D1D1D6`

```
:focus {
  border-color: #007AFF;
  outline: none;
}
```

---

## 🌫️ Glassmorphism (Optional)

For modern iOS feel:

```
backdrop-filter: blur(20px);
background: rgba(255, 255, 255, 0.6);
```

---

## 🎞️ Animations

* Duration: `0.2s – 0.3s`
* Easing: `ease-in-out`

```
transition: all 0.25s ease-in-out;
```

Use for:

* Buttons hover
* Card hover
* Modal transitions

---

## 🌙 Dark Mode

* Background: `#1C1C1E`
* Cards: `#2C2C2E`
* Text: `#FFFFFF`

Tips:

* Reduce brightness of colors
* Maintain contrast ratio
* Avoid pure black (#000)

---

## 📱 UI Style Rules

* Use rounded corners everywhere
* Avoid sharp edges
* Prefer shadows over borders
* Maintain breathing space
* Use thin, minimal icons (SF Symbols style)

---

## 🚀 Best Practices

* Keep UI distraction-free
* Prioritize readability
* Maintain consistent spacing
* Limit color usage
* Test responsiveness
* Support both light & dark modes

---

## 🧩 Enhancements

* Micro interactions (hover, tap feedback)
* Skeleton loaders for loading states
* Smooth page transitions
* Floating action buttons (minimal style)

---

## 📌 Summary

This theme provides:

* Clean and aesthetic UI
* iOS-like smooth experience
* Elegant typography system
* Scalable design structure

Ideal for:

* Dashboards
* SaaS apps
* Admin panels
* Modern web applications

---
