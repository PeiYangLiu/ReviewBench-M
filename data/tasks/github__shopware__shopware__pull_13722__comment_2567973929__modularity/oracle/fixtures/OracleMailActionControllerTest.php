<?php declare(strict_types=1);

use PHPUnit\Framework\TestCase;
use Shopware\Core\Content\Mail\Payload\MailPayload;
use Shopware\Core\Content\Mail\Payload\MailPayloadFactory;
use Shopware\Core\Content\Mail\Service\AbstractMailService;
use Shopware\Core\Content\Mail\Service\MailAttachmentsConfig;
use Shopware\Core\Content\Mail\Service\MailDataProvider;
use Shopware\Core\Content\MailTemplate\Api\MailActionController;
use Shopware\Core\Content\MailTemplate\Service\MailTemplateSendService;
use Shopware\Core\Content\MailTemplate\Service\MailTemplateService;
use Shopware\Core\Framework\Adapter\Twig\StringTemplateRenderer;
use Shopware\Core\Framework\Context;
use Shopware\Core\Framework\DataAbstractionLayer\EntityRepository;
use Shopware\Core\Framework\Validation\DataBag\RequestDataBag;

final class OracleMailActionControllerTest extends TestCase
{
    public function testSendPreservesPayloadAndReturnsMessageSize(): void
    {
        $templateData = [
            'order' => [
                'id' => '0123456789abcdef0123456789abcdef',
            ],
        ];
        $request = new RequestDataBag([
            'recipients' => ['oracle@example.test' => 'Oracle'],
            'contentHtml' => '<p>Oracle</p>',
            'subject' => 'Oracle subject',
            'mailTemplateData' => $templateData,
            'documentIds' => ['document-oracle'],
            'mediaIds' => ['media-oracle'],
        ]);
        $context = Context::createDefaultContext();
        $renderer = $this->createStub(StringTemplateRenderer::class);

        $constructor = new ReflectionMethod(MailActionController::class, '__construct');
        $firstParameter = $constructor->getParameters()[0]->getName();

        if ($firstParameter === 'mailService') {
            $mailService = $this->createMock(AbstractMailService::class);
            $mailService->expects(self::once())
                ->method('send')
                ->with(
                    self::callback(function (array $data): bool {
                        self::assertInstanceOf(MailAttachmentsConfig::class, $data['attachmentsConfig']);
                        self::assertSame(['document-oracle'], $data['documentIds']);
                        self::assertSame(['media-oracle'], $data['mediaIds']);

                        return true;
                    }),
                    self::identicalTo($context),
                    self::identicalTo($templateData),
                )
                ->willReturn(null);

            $controller = new MailActionController(
                $mailService,
                $renderer,
                $this->createStub(EntityRepository::class),
                $this->createStub(MailDataProvider::class),
            );
        } else {
            $sendService = $this->createMock(MailTemplateSendService::class);
            $sendService->expects(self::once())
                ->method('send')
                ->with(
                    self::callback(function (MailPayload $payload): bool {
                        self::assertSame(['oracle@example.test' => 'Oracle'], $payload->recipients);
                        self::assertSame(['document-oracle'], $payload->documentIds);
                        self::assertSame(['media-oracle'], $payload->mediaIds);

                        return true;
                    }),
                    self::identicalTo($context),
                    self::identicalTo($templateData),
                    null,
                )
                ->willReturn(null);

            $controller = new MailActionController(
                $renderer,
                $this->createStub(MailTemplateService::class),
                $sendService,
                new MailPayloadFactory(),
            );
        }

        $response = $controller->send($request, $context);

        self::assertSame('{"size":0}', $response->getContent());
    }
}
