
function DemoGroceryPage() {
    return (
        <>
            <header className="store-header">
                <div>
                    <div className="store-logo">
                        Demo Grocery
                    </div>

                    <div className="store-subtitle">
                        Fresh groceries delivered simply
                    </div>
                </div>

                <nav className="store-nav">
                    <span>Home</span>
                    <span>Vegetables</span>
                    <span>Fruits</span>
                    <span>Groceries</span>
                </nav>

                <div className="cart-icon">
                    🛒
                    <span>2</span>
                </div>
            </header>

            <main className="store-content">
                <section className="store-hero">
                    <div>
                        <span className="hero-label">
                            FRESH EVERY DAY
                        </span>

                        <h1>
                            Everything you need
                            <br />
                            for your kitchen.
                        </h1>

                        <p>
                            Explore fresh vegetables,
                            fruits and everyday
                            grocery products.
                        </p>

                        <button
                            type="button"
                            className="shop-button"
                        >
                            Explore products
                            <span>→</span>
                        </button>
                    </div>

                    <div className="hero-visual">
                        <div className="floating-orb orb-one">
                            🍅
                        </div>

                        <div className="floating-orb orb-two">
                            🥬
                        </div>

                        <div className="floating-orb orb-three">
                            🍎
                        </div>

                        <div className="hero-card">
                            <span>Fresh picks</span>
                            <strong>For every meal.</strong>
                        </div>
                    </div>
                </section>

                <section className="product-section">
                    <div className="section-heading">
                        <div>
                            <span>SHOP</span>
                            <h2>Popular categories</h2>
                        </div>
                    </div>

                    <div className="category-grid">
                        <div className="category-card green">
                            <span>🥬</span>
                            <strong>Vegetables</strong>
                            <small>Fresh produce</small>
                        </div>

                        <div className="category-card yellow">
                            <span>🍎</span>
                            <strong>Fruits</strong>
                            <small>Fresh &amp; healthy</small>
                        </div>

                        <div className="category-card blue">
                            <span>🛒</span>
                            <strong>Groceries</strong>
                            <small>Daily essentials</small>
                        </div>
                    </div>
                </section>
            </main>
        </>
    );
}

export default DemoGroceryPage;