# 🖥️ SmartPC - Tech-Wise Platform

> **Intelligent Device Evaluation & Comparison Platform**

A modern, feature-rich web application for evaluating, comparing, and analyzing computing devices with advanced analytics, market insights, and e-commerce integration.

---

## 📋 Table of Contents

- [Project Overview](#project-overview)
- [Requirements](#requirements)
- [Key Features](#key-features)
- [Technology Stack](#technology-stack)
- [Services & Integrations](#services--integrations)
- [Project Structure](#project-structure)
- [Installation & Setup](#installation--setup)
- [Available Scripts](#available-scripts)
- [Deployment](#deployment)

---

## 🎯 Project Overview

**SmartPC** is a comprehensive platform designed for:

- 📊 **Device Evaluation** - Analyze used/old devices performance
- 🔄 **Device Comparison** - Compare multiple devices side-by-side
- 📈 **Performance Analysis** - Get detailed performance metrics
- 🛍️ **E-commerce Integration** - Browse and purchase devices
- 💬 **Smart Chatbot** - AI-powered support and recommendations
- 📢 **Market Alerts** - Real-time device market notifications
- 💡 **Smart Tips** - Educational content and best practices
- 👤 **User Management** - Authentication and profile management

---

## 📦 Requirements

### Functional Requirements

- ✅ User Authentication & Authorization (Login, Sign Up, Email Verification)
- ✅ Device Evaluation using performance metrics
- ✅ Device Comparison functionality
- ✅ Shopping Cart & Checkout system
- ✅ Payment Processing (Stripe integration)
- ✅ User Dashboard & Profile Management
- ✅ Notification System
- ✅ FAQ & Help Center
- ✅ Responsive UI/UX Design
- ✅ Market Alerts & Smart Tips

### Technical Requirements

- ✅ Modern React with hooks and functional components
- ✅ Client-side routing with protected routes
- ✅ RESTful API integration (Axios)
- ✅ Payment gateway integration (Stripe)
- ✅ OAuth 2.0 (Google Login)
- ✅ Responsive design (Bootstrap + Tailwind CSS)
- ✅ Smooth animations & interactions
- ✅ State management and local storage
- ✅ Production-ready build optimization

### System Requirements

- **Node.js**: v14.0.0 or higher
- **npm**: v6.0.0 or higher
- **Browser**: Modern browsers (Chrome, Firefox, Safari, Edge)
- **Screen Size**: Mobile, Tablet, Desktop responsive

---

## 🚀 Key Features

### 1. **Authentication System**

- User registration with email verification
- Secure login with session management
- Password reset functionality
- Google OAuth integration
- Protected routes for authenticated users

### 2. **Device Evaluation**

- **Used Device Evaluation** - Analyze old devices' performance
- **Performance Analysis** - Detailed metrics and benchmarks
- **Upgrade Results** - Recommendations for device upgrades
- **Laptop Results** - Specific laptop performance analysis

### 3. **Device Comparison**

- Side-by-side device comparison
- Multiple device selection
- Detailed comparison results with visual representation
- Customizable comparison parameters

### 4. **E-Commerce**

- Product catalog with search & filtering
- Shopping cart functionality
- Checkout process
- Stripe payment integration
- Order success confirmation
- Cart management (add, remove, update)

### 5. **User Features**

- **Dashboard** - Personal workspace and quick stats
- **Profile Management** - Edit user information
- **Notifications** - Real-time updates and alerts
- **Favorites** - Save preferred devices
- **Order History** - View past purchases

### 6. **Smart Services**

- **AI Chatbot** - Intelligent customer support
- **Market Alerts** - Price changes and availability notifications
- **Smart Tips** - Personalized device recommendations
- **FAQ Section** - Comprehensive help documentation

### 7. **Content & Information**

- About page with company information
- Contact page for inquiries
- Learn More resources
- Testimonials & Social proof
- FAQ & Help center

---

## 🛠️ Technology Stack

### Frontend Framework

- **React** (v19.2.0) - Modern UI library with hooks
- **React Router DOM** (v7.13.1) - Client-side routing

### Styling & Design

- **Bootstrap** (v5.3.8) - Responsive CSS framework
- **Tailwind CSS** (v4.1.18) - Utility-first CSS
- **Framer Motion** (v12.29.0) - Smooth animations
- **Lucide React** (v0.563.0) - Icon library
- **React Icons** (v5.5.0) - Additional icon set

### Payment & Authentication

- **Stripe** (@stripe/react-stripe-js, @stripe/stripe-js) - Payment processing
- **Google OAuth** (@react-oauth/google) - Social authentication

### HTTP & Data

- **Axios** (v1.13.5) - HTTP client for API calls

### Build & Development

- **Vite** (v7.2.4) - Modern build tool
- **@vitejs/plugin-react** (v5.1.1) - React support
- **ESLint** (v9.39.1) - Code quality
- **PostCSS** & **Autoprefixer** - CSS processing

---

## 🔌 Services & Integrations

### 1. **Authentication Service** (`authService.js`)

```javascript
- User registration & login
- Email verification
- Password management
- Session token handling
- Logout functionality
```

### 2. **Profile Service** (`ProfileService.js`)

```javascript
- Fetch user profile data
- Update user information
- Retrieve user preferences
- Manage user settings
```

### 3. **Favorites Service** (`FavoritesService.js`)

```javascript
- Add/remove favorite devices
- Fetch saved favorites
- Manage favorite list
```

### 4. **Notification Services**

- **NotificationService.js** - Send notifications
- **NotificationListService.js** - Retrieve notification history

### 5. **External Integrations**

- **Stripe API** - Payment processing
- **Google OAuth** - Social login
- **Backend API** - REST endpoints for data

### 6. **Data Services**

- **deviceData.js** - Local device database/mock data

---

## 📁 Project Structure

```
my-app/
├── public/
│   └── _redirects           # Vercel deployment routing
│
├── src/
│   ├── assets/              # Images & media files
│   │   ├── about-img/
│   │   ├── ComparisonResult_img/
│   │   ├── EvaluationPrice_img/
│   │   ├── hero_img/
│   │   ├── learnmore/
│   │   ├── marketalerts-img/
│   │   └── PerformanceResult_img/
│   │
│   ├── components/          # Reusable React components
│   │   ├── nav-bar.jsx              # Navigation header
│   │   ├── footerr.jsx              # Footer component
│   │   ├── heroo.jsx                # Hero banner section
│   │   ├── featuress.jsx            # Features showcase
│   │   ├── perfect-for-everyone.jsx # Target audience
│   │   ├── how-it-works.jsx         # Process explanation
│   │   ├── why-choose.jsx           # Value proposition
│   │   ├── quick-tips.jsx           # Quick tips section
│   │   ├── test-monials.jsx         # User testimonials
│   │   ├── faq-section.jsx          # FAQ component
│   │   └── top-footer.jsx           # Top footer section
│   │
│   ├── pages/               # Page components (routes)
│   │   ├── home-page.jsx                 # Landing page
│   │   ├── about-page.jsx                # Company info
│   │   ├── contact-page.jsx              # Contact form
│   │   ├── faq-page.jsx                  # FAQ page
│   │   ├── learn-more.jsx                # Learning resources
│   │   │
│   │   ├── login-page.jsx                # User login
│   │   ├── sign-up-page.jsx              # Registration
│   │   ├── signup-verify-page.jsx        # Email verification
│   │   ├── verify-email-page.jsx         # Email confirmation
│   │   ├── reset-password-page.jsx       # Password reset
│   │   ├── new-password-page.jsx         # Set new password
│   │   │
│   │   ├── dashboard-pag.jsx             # User dashboard
│   │   ├── profile-page.jsx              # User profile
│   │   ├── notifications-page.jsx        # Notifications
│   │   │
│   │   ├── used-devices-evaluation.jsx   # Device evaluation
│   │   ├── performance-analysis.jsx      # Performance metrics
│   │   ├── upgrade-results-page.jsx      # Upgrade recommendations
│   │   ├── laptop-results-page.jsx       # Laptop analysis
│   │   ├── compare-devices-page.jsx      # Device comparison
│   │   │
│   │   ├── chatbot-page.jsx              # AI chatbot
│   │   ├── smart-tips.jsx                # Smart recommendations
│   │   ├── market-alerts.jsx             # Market notifications
│   │   │
│   │   ├── cart-page.jsx                 # Shopping cart
│   │   ├── product-details-page.jsx      # Product details
│   │   ├── checkout-page.jsx             # Checkout process
│   │   ├── order-success-page.jsx        # Order confirmation
│   │   ├── FeedbackModal.jsx             # Feedback component
│   │
│   ├── services/            # API & data services
│   │   ├── authService.js           # Authentication
│   │   ├── ProfileService.js         # User profile
│   │   ├── FavoritesService.js       # Favorites management
│   │   ├── NotificationService.js    # Notifications
│   │   ├── NotificationListService.js # Notification list
│   │
│   ├── styles/              # CSS files for pages
│   │   ├── login.css
│   │   ├── signup.css
│   │   ├── navbar.css
│   │   ├── hero.css
│   │   ├── features.css
│   │   ├── CartPage.css
│   │   ├── CheckoutPage.css
│   │   ├── ProductDetailsPage.css
│   │   ├── PerformanceAnalysis.css
│   │   ├── CompareDevicesPage.css
│   │   ├── UsedDeviceEvaluation.css
│   │   ├── Chatbot.css
│   │   ├── FeedbackModal.css
│   │   ├── NotificationsPage.css
│   │   ├── OrderSuccessPage.css
│   │   ├── ProfilePage.css
│   │   └── upgrade-results-page.css
│   │
│   ├── comparison-result-page/
│   │   ├── comparison-result-page.jsx
│   │   └── comparison-result-page.css
│   │
│   ├── evaluation-result/
│   │   ├── evaluation-result.jsx
│   │   └── evaluation-result.css
│   │
│   ├── performance-result/
│   │   ├── performance-result.jsx
│   │   └── performance-result.css
│   │
│   ├── data/
│   │   └── deviceData.js            # Device data/mock database
│   │
│   ├── App.jsx              # Main application component
│   ├── main.jsx             # Entry point
│   └── index.css             # Global styles
│
├── eslint.config.js         # ESLint configuration
├── vite.config.js           # Vite build configuration
├── vercel.json              # Vercel deployment config
├── package.json             # Dependencies & scripts
└── README.md                # This file
```

---

## 💾 Installation & Setup

### 1. Clone the Repository

```bash
git clone <repository-url>
cd my-app
```

### 2. Install Dependencies

```bash
npm install
```

### 3. Environment Configuration

Create a `.env.local` file in the root directory:

```bash
VITE_API_BASE_URL=your_api_base_url
VITE_STRIPE_PUBLIC_KEY=your_stripe_public_key
VITE_GOOGLE_CLIENT_ID=your_google_client_id
```

### 4. Start Development Server

```bash
npm run dev
```

The application will be available at `http://localhost:5173`

---

## 🚀 Available Scripts

### Development

```bash
npm run dev
```

Starts the Vite development server with hot module replacement.

### Build for Production

```bash
npm run build
```

Creates an optimized production build in the `dist/` directory.

### Preview Production Build

```bash
npm run preview
```

Serves the production build locally for testing.

### Linting

```bash
npm run lint
```

Runs ESLint to check code quality and style.

---

## 📱 Key User Journeys

### 1. New User Journey

1. Landing on **Home Page**
2. View **Features & Benefits**
3. Click **Sign Up**
4. Fill registration form
5. **Email Verification**
6. Complete profile setup
7. Access **Dashboard**

### 2. Device Evaluation Journey

1. Navigate to **Used Device Evaluation**
2. Input device specifications
3. Submit for analysis
4. View **Evaluation Results**
5. Get upgrade recommendations
6. Add to cart or save as favorite

### 3. Device Comparison Journey

1. Go to **Compare Devices**
2. Select multiple devices
3. View **Comparison Results**
4. Analyze specifications
5. Make purchase decision

### 4. E-Commerce Journey

1. Browse **Products**
2. View **Product Details**
3. Add to **Shopping Cart**
4. Proceed to **Checkout**
5. Complete **Payment** (Stripe)
6. View **Order Success**
7. Receive order confirmation

---

## 🔐 Authentication & Security

- **Protected Routes**: Only authenticated users can access certain pages
- **Session Management**: User login state stored in local storage
- **Email Verification**: Account confirmation via email
- **Password Security**: Password reset with verification
- **OAuth Integration**: Secure Google login option

---

## 🎨 Design Features

- **Responsive Design** - Works seamlessly on all devices
- **Modern UI** - Clean, professional interface
- **Smooth Animations** - Framer Motion transitions
- **Accessibility** - WCAG compliant components
- **Dark Mode Ready** - Built with theme flexibility
- **Brand Consistency** - Unified styling across all pages

---

## 🚀 Deployment

### Deploy to Vercel

```bash
npm run build
# Push to GitHub
# Connect repository to Vercel
# Automatic deployment on push
```

The `vercel.json` file is configured for optimal Vercel deployment with proper routing.

---

## 📊 Performance Optimizations

- ✅ Vite for fast builds
- ✅ Code splitting via React Router
- ✅ Image optimization
- ✅ CSS optimization with Tailwind
- ✅ Lazy loading components
- ✅ Minified production builds

---

## 🤝 Contributing

1. Create a feature branch: `git checkout -b feature/feature-name`
2. Commit changes: `git commit -m 'Add feature'`
3. Push to branch: `git push origin feature/feature-name`
4. Submit a pull request

---

## 📝 License

This project is proprietary and confidential. All rights reserved.

---

## 📧 Support

For support and inquiries:

- 📧 Email: support@smartpc.com
- 💬 Use our in-app chatbot
- 📞 Contact page on the website

---

## 🙏 Acknowledgments

Built with ❤️ using modern web technologies and best practices.

---

**Last Updated**: June 2026  
**Version**: 1.0.0  
**Status**: Production Ready ✅
