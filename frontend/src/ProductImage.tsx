import { useState } from "react";

const assets: Record<string, string> = {
  "Mechanical keyboard": "keyboard",
  "Noise cancelling headphones": "headphones",
  "USB-C docking station": "dock",
  "Ergonomic desk chair": "chair",
  "Portable SSD 1TB": "ssd",
  "Smart desk lamp": "lamp",
  "Webcam 4K": "webcam",
  "Laptop stand": "stand",
};

export function ProductImage({
  name,
  large = false,
}: {
  name: string;
  large?: boolean;
}) {
  const [failed, setFailed] = useState(false);
  const asset = assets[name];
  return (
    <span className={`ops-product-photo${large ? " is-large" : ""}`}>
      {asset && !failed ? (
        <img
          src={`/products/${asset}.webp`}
          alt={`${name} · illustrative product photo`}
          width="384"
          height="384"
          loading="lazy"
          decoding="async"
          onError={() => setFailed(true)}
        />
      ) : (
        <span role="img" aria-label={`${name} · image unavailable`}>
          {name.slice(0, 1)}
        </span>
      )}
    </span>
  );
}
