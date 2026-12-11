from datetime import date

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from posts.image_services import (
    ImageProviderError,
    attach_candidate,
    choose_image,
)
from posts.models import Category, Post, TopicLog

CATEGORY_NAMES = {
    "Technology": {"fr": "technologie", "ar": "التقنية"},
    "Programming": {"fr": "programmation", "ar": "البرمجة"},
    "Artificial Intelligence": {
        "fr": "intelligence artificielle",
        "ar": "الذكاء الاصطناعي",
    },
    "Science": {"fr": "sciences", "ar": "العلوم"},
    "Health and Wellness": {"fr": "santé et bien-être", "ar": "الصحة والعافية"},
    "Business": {"fr": "entreprise", "ar": "الأعمال"},
    "Finance": {"fr": "finance", "ar": "التمويل"},
    "Education": {"fr": "éducation", "ar": "التعليم"},
    "Travel": {"fr": "voyage", "ar": "السفر"},
    "Food and Cooking": {"fr": "cuisine", "ar": "الطعام والطبخ"},
    "Lifestyle": {"fr": "mode de vie", "ar": "أسلوب الحياة"},
    "Culture and Arts": {"fr": "culture et arts", "ar": "الثقافة والفنون"},
    "Sports": {"fr": "sport", "ar": "الرياضة"},
    "Personal Development": {
        "fr": "développement personnel",
        "ar": "التنمية الشخصية",
    },
    "Opinion": {"fr": "opinion", "ar": "الرأي"},
}


class Command(BaseCommand):
    help = "Create one auto-generated daily article per configured language."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")
        parser.add_argument("--topic", default="")
        parser.add_argument("--category", default="")

    def handle(self, *args, **options):
        run_date = timezone.localdate()
        languages = list(dict.fromkeys(settings.DAILY_ARTICLE_LANGUAGES))
        supported_languages = {code for code, _ in settings.LANGUAGES}
        unsupported_languages = set(languages) - supported_languages
        if not languages or unsupported_languages:
            raise CommandError(
                "DAILY_ARTICLE_LANGUAGES must contain supported language codes "
                f"({', '.join(sorted(supported_languages))})."
            )

        topic = (options["topic"] or "").strip()
        category_name = (options["category"] or "").strip() or "Technology"
        if options["dry_run"]:
            category = Category.objects.filter(name__iexact=category_name).first()
            if category is None:
                category = Category(name=category_name, slug=slugify(category_name))
        else:
            category, _ = Category.objects.get_or_create(
                name=category_name,
                defaults={"slug": slugify(category_name)},
            )

        if not topic:
            topic = self._topic_for_date(category_name, run_date)

        if options["dry_run"]:
            for language_code in languages:
                title, _, _ = self._article_content(
                    topic,
                    category_name,
                    language_code,
                )
                self.stdout.write(f"DRY RUN language={language_code} title={title}")
            candidate = choose_image(topic, category.name, dry_run=True)
            self.stdout.write(
                f"DRY RUN provider={candidate.kind} id={candidate.provider_id} "
                f"credit={candidate.credit or '(none)'}"
            )
            return

        if TopicLog.objects.filter(topic__iexact=topic).exists():
            self.stdout.write(
                self.style.WARNING("This topic has already been covered.")
            )
            return
        if Post.objects.filter(
            is_auto_generated=True,
            published_at__date=run_date,
        ).exists():
            self.stdout.write(
                self.style.WARNING("Today's auto-generated articles already exist.")
            )
            return

        author = get_user_model().objects.filter(is_staff=True).first()
        if author is None:
            author = get_user_model().objects.filter(is_superuser=True).first()
        if author is None:
            raise CommandError(
                "Create a staff or superuser account before generating articles."
            )

        posts_and_candidates = []
        seen_image_ids = set()
        for language_code in languages:
            title, excerpt, body = self._article_content(
                topic,
                category_name,
                language_code,
            )
            post = Post(
                title=title,
                body=body,
                excerpt=excerpt,
                status=Post.Status.PUBLISHED,
                author=author,
                is_auto_generated=True,
                language=language_code,
            )
            try:
                candidate = choose_image(
                    title,
                    self._category_name(category_name, language_code),
                )
            except ImageProviderError as exc:
                self.stdout.write(
                    self.style.WARNING(f"No cover selected for {language_code}: {exc}")
                )
                candidate = None
            if candidate and candidate.provider_id in seen_image_ids:
                candidate = None
            if candidate:
                seen_image_ids.add(candidate.provider_id)
            posts_and_candidates.append((post, candidate, title, language_code))

        written_names = []
        try:
            with transaction.atomic():
                for post, candidate, title, language_code in posts_and_candidates:
                    post.save()
                    post.categories.add(category)
                    if candidate is not None:
                        written_names.extend(
                            attach_candidate(
                                post,
                                candidate,
                                title,
                                self._category_name(category_name, language_code),
                            )
                        )
                        post.save(
                            update_fields=[
                                "cover_image",
                                "cover_thumbnail",
                                "cover_alt",
                                "image_credit",
                                "image_source_url",
                                "image_license",
                                "image_source_id",
                                "image_kind",
                            ]
                        )
                TopicLog.objects.create(
                    topic=topic,
                    category=category,
                    run_date=run_date,
                )
        except Exception as exc:
            for name in written_names:
                posts_and_candidates[0][0].cover_image.storage.delete(name)
            raise CommandError(f"The articles could not be saved: {exc}") from exc

        for post, _, _, _ in posts_and_candidates:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Created {post.get_absolute_url()} in {post.language} "
                    f"with {post.image_kind or 'no'} cover "
                    f"(id={post.image_source_id or 'none'})."
                )
            )

    def _topic_for_date(self, category_name, run_date):
        topics = (
            f"Understanding {category_name}",
            f"{category_name} trends to watch",
            f"A practical {category_name} guide",
        )
        return topics[(run_date - date(2000, 1, 1)).days % len(topics)]

    @staticmethod
    def _category_name(category_name, language_code):
        return CATEGORY_NAMES.get(category_name, {}).get(language_code, category_name)

    def _article_content(self, topic, category_name, language_code):
        category = self._category_name(category_name, language_code)
        if topic.startswith("Understanding "):
            topic_kind = "understanding"
            subject = topic.removeprefix("Understanding ")
        elif topic.endswith(" trends to watch"):
            topic_kind = "trends"
            subject = topic.removesuffix(" trends to watch")
        elif topic.startswith("A practical ") and topic.endswith(" guide"):
            topic_kind = "guide"
            subject = topic.removeprefix("A practical ").removesuffix(" guide")
        else:
            topic_kind = "custom"
            subject = topic

        if language_code == "fr":
            titles = {
                "understanding": f"Comprendre {category}",
                "trends": f"Les évolutions de {category} à suivre",
                "guide": f"Guide pratique de {category}",
                "custom": topic,
            }
            title = titles[topic_kind]
            excerpt = f"Un guide Fieldnotes consacré à {category}."
            body = (
                f"# {title}\n\n"
                f"Pour aborder {subject}, mieux vaut partir des besoins concrets "
                "plutôt que des effets de mode. Ce guide rassemble des repères "
                "pour comprendre le sujet, évaluer les informations disponibles "
                "et choisir une démarche adaptée.\n\n"
                "## Les bons repères\n\n"
                f"Dans le domaine de {category}, comparez les sources, vérifiez "
                "les faits et distinguez les résultats établis des hypothèses. "
                "Le contexte compte autant que les outils ou les tendances.\n\n"
                "## Passer à l'action\n\n"
                "Commencez par une petite expérimentation mesurable. Notez ce qui "
                "fonctionne, ce qui reste incertain, puis ajustez votre approche "
                "à partir des résultats."
            )
            return title, excerpt, body

        if language_code == "ar":
            titles = {
                "understanding": f"فهم {category}",
                "trends": f"اتجاهات {category} الجديرة بالمتابعة",
                "guide": f"دليل عملي في {category}",
                "custom": topic,
            }
            title = titles[topic_kind]
            excerpt = f"دليل من فيلدنوتس حول {category}."
            body = (
                f"# {title}\n\n"
                f"لفهم موضوع {subject}، من الأفضل البدء بالحاجات الواقعية "
                "والأسئلة التي يطرحها الناس، لا بملاحقة كل جديد. يجمع هذا الدليل "
                "أفكاراً تساعد على تكوين صورة واضحة واختيار خطوات مناسبة.\n\n"
                "## ما الذي يستحق الانتباه؟\n\n"
                f"في مجال {category}، قارنوا بين المصادر وتحققوا من الأدلة، "
                "وفرّقوا بين النتائج المؤكدة والافتراضات. فالسياق مهم بقدر أهمية "
                "الأدوات والاتجاهات.\n\n"
                "## خطوات عملية\n\n"
                "ابدؤوا بتجربة صغيرة يمكن قياس نتائجها. سجّلوا ما نجح وما بقي "
                "غير واضح، ثم حسّنوا النهج استناداً إلى ما تعلمتموه."
            )
            return title, excerpt, body

        title = topic
        excerpt = f"A daily Fieldnotes guide to {topic}."
        body = (
            f"# {topic}\n\n"
            f"{topic} is best approached through practical questions rather than "
            "novelty alone. This guide offers useful context for understanding the "
            "subject, weighing the available evidence, and choosing a sensible "
            "course of action.\n\n"
            "## What to consider\n\n"
            f"In {category_name}, compare reliable sources, check the evidence, "
            "and distinguish established findings from assumptions. Context matters "
            "as much as tools and trends.\n\n"
            "## Practical next steps\n\n"
            "Start with one small, measurable experiment. Record what works and "
            "what remains uncertain, then adjust your approach based on the results."
        )
        return title, excerpt, body
