import { useT } from "../i18n";

const NUTRIENTS = [
  ["Energy", "energy_kcal", "kcal"],
  ["Sugar", "sugars_g", "g"],
  ["Carbohydrates", "carbohydrates_g", "g"],
  ["Fat", "fat_g", "g"],
  ["Protein", "protein_g", "g"],
  ["Sodium", "sodium_g", "g"],
];

function ProductResult({ product, barcode = "" }) {
  const t = useT();
  return (
    <div className="product-result">
      <h3>{product.product_name || t("Product Found")}</h3>
      <p>{t("Brand")}: {product.brands || t("Not available")}</p>
      <p>{t("Quantity")}: {product.quantity || t("Not available")}</p>
      {barcode && <p>{t("Barcode")}: {barcode}</p>}
      <p>{t("Database Source")}: {product.source || t("Not available")}</p>

      <h4>{t("Ingredients")}</h4>
      <p>{product.ingredients_text || t("Not available")}</p>

      <h4>{t("Allergens")}</h4>
      <p>{product.allergens?.join(", ") || t("Not listed")}</p>

      <h4>{t("Nutrition per 100 g")}</h4>
      {NUTRIENTS.map(([name, key, unit]) => {
        const value = product.nutrition_per_100g?.[key];
        return (
          <p key={key}>
            {t(name)}: {value === null || value === undefined ? t("Not available") : `${Number(value.toFixed(3))} ${unit}`}
          </p>
        );
      })}
    </div>
  );
}

export default ProductResult;
