<?php

declare(strict_types=1);

require '/workspace/vendor/autoload.php';

use PrestaShop\PrestaShop\Core\CommandBus\CommandBusInterface;
use PrestaShop\PrestaShop\Core\Domain\Category\Command\AddCategoryCommand;
use PrestaShop\PrestaShop\Core\Domain\Category\ValueObject\CategoryId;
use PrestaShop\PrestaShop\Core\Form\IdentifiableObject\DataHandler\CategoryFormDataHandler;
use PrestaShop\PrestaShop\Core\Image\Uploader\ImageUploaderInterface;
use Symfony\Component\HttpFoundation\File\UploadedFile;

$bus = new class implements CommandBusInterface {
    public $handled;

    public function handle($command)
    {
        $this->handled = $command;
        return new CategoryId(51);
    }
};

$uploader = new class implements ImageUploaderInterface {
    public function upload($entityId, UploadedFile $uploadedImage)
    {
        throw new RuntimeException('No image should be uploaded for null inputs');
    }
};

$handler = new CategoryFormDataHandler($bus, $uploader, $uploader, $uploader);
$id = $handler->create([
    'name' => [1 => 'Oracle category'],
    'link_rewrite' => [1 => 'oracle-category'],
    'active' => true,
    'id_parent' => 1,
    'description' => [1 => 'Oracle description'],
    'additional_description' => [1 => ''],
    'meta_title' => [1 => 'Oracle title'],
    'meta_description' => [1 => 'Oracle metadata'],
    'meta_keyword' => [1 => 'oracle'],
    'group_association' => [1],
    'shop_association' => [1],
    'cover_image' => null,
    'thumbnail_image' => null,
    'menu_thumbnail_images' => [],
]);

if ($id !== 51 || !$bus->handled instanceof AddCategoryCommand) {
    throw new RuntimeException('Category creation did not dispatch and return the expected ID');
}

echo "ORACLE_PASS tests=1 assertions=2\n";
