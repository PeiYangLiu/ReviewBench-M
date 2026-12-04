<?php

declare(strict_types=1);

namespace Contao\CoreBundle\Tests\Contao;

use Contao\Model;
use Contao\System;

require_once __DIR__ . '/core-bundle/tests/Contao/ModelTest.php';

final class OracleModelVirtualFieldsTest extends ModelTest
{
    public function testSetRowExpandsVirtualFields(): void
    {
        $GLOBALS['TL_DCA']['tl_oracle']['fields'] = [
            'foo' => ['saveTo' => 'jsonData'],
            'empty' => ['saveTo' => 'jsonData'],
        ];

        System::getContainer()->set('contao.data_container.virtual_fields_handler', new class {
            public function expandFields(array $record, string $table): array
            {
                return [
                    'lorem' => $record['lorem'],
                    'foo' => 'bar',
                ];
            }
        });

        $model = new class() extends Model {
            protected static $strTable = 'tl_oracle';

            public function __construct()
            {
            }
        };

        $model->setRow([
            'lorem' => 'ipsum',
            'jsonData' => json_encode(['foo' => 'bar'], JSON_THROW_ON_ERROR),
        ]);

        self::assertSame('ipsum', $model->lorem);
        self::assertSame('bar', $model->foo);
        self::assertNull($model->empty);
    }
}
