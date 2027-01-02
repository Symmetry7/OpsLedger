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

const skuAssets: Record<string, string> = {
  "KEY-MECH-87": "keyboard",
  "AUDIO-NC-02": "headphones",
  "DOCK-USB-C": "dock",
  "CHAIR-ERG": "chair",
  "SSD-1TB": "ssd",
  "LAMP-SMART": "lamp",
  "CAM-4K": "webcam",
  "STAND-ALU": "stand",
};

export function ProductImage({
  name,
  sku,
  large = false,
}: {
  name: string;
  sku?: string;
  large?: boolean;
}) {
  const [failed, setFailed] = useState(false);
  const asset = (sku && skuAssets[sku]) || assets[name];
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
