<?php
$press = parse_ini_file('/etc/inkwell/press.ini');
$message = null;
$link = null;

// Script files have no business in the artwork folder.
const BLOCKED = ['php', 'php3', 'php4', 'php5', 'php7', 'php8', 'phar', 'phps', 'cgi', 'sh'];

if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    $file = $_FILES['artwork'] ?? null;
    if (!is_array($file) || $file['error'] !== UPLOAD_ERR_OK) {
        $message = 'The upload failed. Files may be up to 2 MB.';
    } else {
        $extension = strtolower(pathinfo($file['name'], PATHINFO_EXTENSION));
        if (!preg_match('/^[a-z0-9]{1,8}$/', $extension) || in_array($extension, BLOCKED, true)) {
            $message = 'This file type is not allowed.';
        } elseif (@getimagesize($file['tmp_name']) === false) {
            $message = 'This does not look like an image.';
        } else {
            $name = bin2hex(random_bytes(12)) . '.' . $extension;
            if (move_uploaded_file($file['tmp_name'], __DIR__ . '/uploads/' . $name)) {
                $message = 'Thank you! Your artwork is queued for ' . $press['queue'] . '.';
                $link = '/uploads/' . $name;
            } else {
                $message = 'The artwork could not be stored.';
            }
        }
    }
}
?>
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Inkwell Print Shop</title>
  <link rel="stylesheet" href="/style.css">
</head>
<body>
<main>
  <h1>Inkwell</h1>
  <p>Posters, cards and booklets, printed overnight. Send us your artwork as an image and we take care of the rest.</p>
  <form method="post" enctype="multipart/form-data">
    <label for="artwork">Artwork (JPG, PNG or GIF, up to 2 MB)</label>
    <input id="artwork" type="file" name="artwork" required>
    <button>Send to print</button>
  </form>
  <?php if ($message !== null): ?>
  <p class="message"><?= htmlspecialchars($message) ?>
    <?php if ($link !== null): ?><a href="<?= htmlspecialchars($link) ?>">View your file</a><?php endif ?></p>
  <?php endif ?>
</main>
<footer><a href="/hours.phtml">Opening hours</a></footer>
</body>
</html>
