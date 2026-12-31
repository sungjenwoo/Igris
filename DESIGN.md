# Your own look for Igris

## The easy way

In Igris, open **Settings** and look for **His look**.

- **Choose a picture** gives him a new face.
- **Side** and **Buttons** change his colours.
- **Back to his first look** undoes both.

A picture with a see-through background looks best, about 900 pixels wide and 1000 high. While he rests, the picture gets dark.

## The full way

**Open the design folder** opens a folder that is all yours. Updates never change it. After a change there, press **Show changes from the folder**.

### A new face

Put a picture in the folder and name it `face.png`. These also work: `face.svg`, `face.webp`, `face.jpg`, `face.gif`.

To make the eyes glow, sleep and pulse as they do now, use `face.svg` and put `class="eyes"` on the eyes.

To go back to the first face, take your picture out of the folder.

### New colours and letters

Write in `my.css`. For example:

```css
:root {
  --side: #1c1440;   /* the big field behind his face */
  --bg: #0f1115;     /* the main background */
  --card: #181b21;   /* boxes */
  --ink: #eef0f4;    /* text */
  --mut: #a4adbb;    /* quiet text */
  --red: #7a5cff;    /* buttons and marks */
}
[data-mood="resting"] aside { background: #0d0a20; }   /* while he rests */
h1 { font-family: Georgia, serif; }
```

You can use your own pictures and letters from the same folder, for example `aside { background-image: url(castle.png); background-size: cover; }`.

If something looks broken, empty `my.css` and press **Show changes from the folder**.
