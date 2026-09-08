# Zellers – Online Marketplace

Zellers is a full-stack online marketplace application where users can browse products, search and filter listings, add products to their wishlist or cart, purchase items, sell their own products, communicate with other users through chat, and manage their account.

The project is built with a modular React architecture and includes authentication, state management, product management, wishlist, cart, notifications, purchasing, and real-time-style communication features.

---

## 🚀 Features

### 🔐 Authentication & Authorization
- User registration and login
- Authentication state management
- Protected routes for authenticated users
- Account management
- Access control for user-specific pages

### 🛍️ Product Marketplace
- Browse marketplace products
- Product details page
- Search products by:
  - Product name
  - Category
  - Location
- Category-based filtering
- Brand filtering
- Responsive product cards
- Seller information
- Product listing management

### ❤️ Wishlist
- Add/remove products from wishlist
- Persistent wishlist state
- Dedicated wishlist page
- Wishlist state management

### 🛒 Shopping Cart
- Add products to cart
- Remove products from cart
- Cart sidebar
- Cart management using shared state
- Dedicated cart page

### 💳 Purchasing
- Product purchase flow
- Payment gateway interface
- Purchase details
- Order success page
- My Purchases section

### 🏷️ Selling Products
- Sell products through a dedicated interface
- Create product listings
- View personal listings
- Edit existing listings
- Seller information

### 💬 Chat
- Chat list
- Individual chat window
- User-to-user communication architecture
- Chat state managed through a dedicated feature slice

### 🔔 Notifications
- Notification management
- Notification state handled through a dedicated Redux slice

### 📱 Responsive UI
- Responsive layouts for desktop, tablet, and mobile
- Responsive navigation
- Responsive product grids
- Mobile filter drawer
- Responsive cart and marketplace components

---

## 🧰 Tech Stack

### Frontend
- React
- JavaScript (ES6+)
- Tailwind CSS
- React Router
- Lucide React

### State Management
- React Context API
- Redux Toolkit

### Build Tool
- Vite

### Data & Storage
- Local product data
- Application configuration
- Client-side state management

### Backend
- Backend/API integration for application functionality

---

## 📁 Project Structure

```text
src/
├── App.jsx
├── config.js
├── index.css
├── main.jsx
│
├── app/
│   └── store.js
│
├── assets/
│   ├── Product images
│   ├── hero.png
│   ├── marketplace.png
│   ├── loader.json
│   └── ...
│
├── components/
│   ├── CartSidebar.jsx
│   ├── categories.jsx
│   ├── FilterDrawer.jsx
│   ├── FilterSidebar.jsx
│   ├── footer.jsx
│   ├── hero.jsx
│   ├── Loader.jsx
│   ├── navbar.jsx
│   ├── productcard.jsx
│   ├── ProtectedRoute.jsx
│   ├── scrolltotop.jsx
│   ├── SellerInfo.jsx
│   └── SellItemModal.jsx
│
├── constants/
│   └── brands.js
│
├── context/
│   ├── AuthContext.jsx
│   ├── CartContext.jsx
│   └── WishlistContext.jsx
│
├── data/
│   └── products.jsx
│
├── features/
│   ├── chat/
│   │   └── chatSlice.js
│   ├── notifications/
│   │   └── notificationsSlice.js
│   ├── products/
│   │   └── productsSlice.js
│   └── wishlist/
│       └── wishlistSlice.js
│
├── pages/
│   ├── Account.jsx
│   ├── Cart.jsx
│   ├── EditProduct.jsx
│   ├── home.jsx
│   ├── Layout.jsx
│   ├── Login.jsx
│   ├── MyListings.jsx
│   ├── MyPurchases.jsx
│   ├── OrderSuccess.jsx
│   ├── PaymentGateway.jsx
│   ├── ProductDetails.jsx
│   ├── PurchaseDetails.jsx
│   ├── Wishlist.jsx
│   │
│   └── Chat/
│       ├── ChatList.jsx
│       └── ChatWindow.jsx
│
└── utils/
