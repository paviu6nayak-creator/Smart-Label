const NUTRIENTS = [
  ["Energy", "energy_kcal", "kcal"],
  ["Sugar", "sugars_g", "g"],
  ["Carbohydrates", "carbohydrates_g", "g"],
  ["Fat", "fat_g", "g"],
  ["Protein", "protein_g", "g"],
  ["Sodium", "sodium_g", "g"],
];

function ProductResult({ product }) {
  return (
    <div className="product-result">
      <h3>{product.product_name || "Product Found"}</h3>
      <p>Brand: {product.brands || "Not available"}</p>
      <p>Quantity: {product.quantity || "Not available"}</p>
      <p>Barcode: {product.code || "Not available"}</p>
      <p>Database Source: {product.source || "Not available"}</p>

      <h4>Ingredients</h4>
      <p>{product.ingredients_text || "Not available"}</p>

      <h4>Allergens</h4>
      <p>{product.allergens?.join(", ") || "Not listed"}</p>

      <h4>Nutrition per 100 g</h4>
      {NUTRIENTS.map(([name, key, unit]) => {
        const value = product.nutrition_per_100g?.[key];
        return (
          <p key={key}>
            {name}: {value === null || value === undefined ? "Not available" : `${Number(value.toFixed(3))} ${unit}`}
          </p>
        );
      })}
    </div>
  );
}

export default ProductResult;
